import os
import sqlite3
from datetime import datetime, date


class Database:
    def __init__(self, db_path):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_tables()

    def _init_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                phone_number TEXT UNIQUE NOT NULL,
                company_name TEXT,
                contact_name TEXT,
                source_url TEXT,
                industry TEXT,
                status TEXT DEFAULT 'new',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_contacted_at TIMESTAMP,
                message_count INTEGER DEFAULT 0,
                notes TEXT
            );

            CREATE TABLE IF NOT EXISTS sent_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_id INTEGER NOT NULL,
                message_text TEXT,
                wa_message_id TEXT,
                status TEXT,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (lead_id) REFERENCES leads(id)
            );

            CREATE TABLE IF NOT EXISTS discovery_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                query TEXT,
                results_count INTEGER DEFAULT 0,
                new_leads INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_leads_phone ON leads(phone_number);
            CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status);
            CREATE INDEX IF NOT EXISTS idx_messages_lead ON sent_messages(lead_id);
        """)
        self.conn.commit()

    def phone_exists(self, phone_number):
        cur = self.conn.execute(
            "SELECT id FROM leads WHERE phone_number = ?", (phone_number,)
        )
        return cur.fetchone() is not None

    def insert_lead(self, phone_number, company_name=None, source_url=None, industry=None):
        if self.phone_exists(phone_number):
            return None
        try:
            cur = self.conn.execute(
                """INSERT INTO leads (phone_number, company_name, source_url, industry)
                   VALUES (?, ?, ?, ?)""",
                (phone_number, company_name, source_url, industry),
            )
            self.conn.commit()
            return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def insert_leads_batch(self, leads):
        """leads: list of (phone_number, company_name, source_url, industry)"""
        new_ids = []
        for lead in leads:
            lid = self.insert_lead(*lead)
            if lid:
                new_ids.append(lid)
        return new_ids

    def get_pending_leads(self, limit=10):
        cur = self.conn.execute(
            """SELECT id, phone_number, company_name, source_url, industry
               FROM leads
               WHERE status = 'new'
               ORDER BY created_at ASC
               LIMIT ?""",
            (limit,),
        )
        return cur.fetchall()

    def update_lead_status(self, lead_id, status, wa_message_id=None, notes=None):
        now = datetime.utcnow().isoformat()
        if status == "contacted":
            self.conn.execute(
                """UPDATE leads
                   SET status = ?, last_contacted_at = ?, message_count = message_count + 1, notes = ?
                   WHERE id = ?""",
                (status, now, notes, lead_id),
            )
        else:
            self.conn.execute(
                "UPDATE leads SET status = ?, notes = ? WHERE id = ?",
                (status, notes, lead_id),
            )
        if wa_message_id:
            self.conn.execute(
                """INSERT INTO sent_messages (lead_id, message_text, wa_message_id, status)
                   VALUES (?, ?, ?, ?)""",
                (lead_id, notes or "", wa_message_id, status),
            )
        self.conn.commit()

    def get_daily_message_count(self):
        today = date.today().isoformat()
        cur = self.conn.execute(
            """SELECT COUNT(*) as cnt FROM leads
               WHERE last_contacted_at >= ?""",
            (today,),
        )
        return cur.fetchone()["cnt"]

    def log_discovery(self, query, results_count, new_leads):
        self.conn.execute(
            "INSERT INTO discovery_log (query, results_count, new_leads) VALUES (?, ?, ?)",
            (query, results_count, new_leads),
        )
        self.conn.commit()

    def get_stats(self):
        cur = self.conn.execute("SELECT COUNT(*) as total FROM leads")
        total = cur.fetchone()["total"]
        cur = self.conn.execute("SELECT COUNT(*) as cnt FROM leads WHERE status = 'new'")
        pending = cur.fetchone()["cnt"]
        cur = self.conn.execute("SELECT COUNT(*) as cnt FROM leads WHERE status = 'contacted'")
        contacted = cur.fetchone()["cnt"]
        return {"total_leads": total, "pending": pending, "contacted": contacted}

    def close(self):
        self.conn.close()
