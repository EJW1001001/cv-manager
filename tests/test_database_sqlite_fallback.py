import unittest
from concurrent.futures import ThreadPoolExecutor

from psycopg.types.json import Jsonb

from Database.database import Database


class DatabaseFallbackTests(unittest.TestCase):
    def test_database_falls_back_to_sqlite_when_postgres_is_unavailable(self):
        db = Database(host='127.0.0.1', port=1, database='missing', user='missing', password='missing')

        self.assertTrue(db.use_sqlite)
        self.assertEqual(
            'applications',
            db.fetch_one(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='applications'"
            )['name'],
        )
        db.close()

    def test_sqlite_connection_can_be_used_by_background_job_thread(self):
        db = Database(host='127.0.0.1', port=1, database='missing', user='missing', password='missing')

        with ThreadPoolExecutor(max_workers=1) as executor:
            result = executor.submit(
                db.fetch_one,
                "SELECT name FROM sqlite_master WHERE type='table' AND name='applications'",
            ).result()

        self.assertEqual('applications', result['name'])
        db.close()

    def test_sqlite_translates_postgres_placeholders_and_jsonb(self):
        db = Database(host='127.0.0.1', port=1, database='missing', user='missing', password='missing')

        row = db.execute_returning(
            """
            INSERT INTO resume_drafts(
                job_description, admissibility_percent, resume_json,
                resume_latex, pdf_path, docx_path, resume_id
            )
            VALUES(%s,%s,%s,%s,%s,%s,%s)
            RETURNING id, job_description, resume_json
            """,
            ("Python 80% role", 30, Jsonb({"ats_score": 85}), "", "", "", None),
        )

        self.assertEqual("Python 80% role", row["job_description"])
        self.assertEqual('{"ats_score": 85}', row["resume_json"])
        db.close()


if __name__ == '__main__':
    unittest.main()
