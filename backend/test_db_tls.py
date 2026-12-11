"""
KadaiMate - Isolated Database TLS Configuration Tests
Verifies TiDB Cloud strict TLS defaults, certifi fallback, optional DB_SSL_CA,
and local MySQL development compatibility without connecting to any database.
"""

import unittest
from unittest.mock import patch

import certifi

from backend import database


class TestDatabaseTLSConfig(unittest.TestCase):
    """Unit tests for _is_tidb_cloud and _build_db_config."""

    def test_tidb_cloud_uses_certifi_and_full_verification_by_default(self):
        with (
            patch.object(database, "DB_HOST", "gateway01.ap-southeast-1.prod.aws.tidbcloud.com"),
            patch.object(database, "DB_PORT", 4000),
            patch.object(database, "DB_SSL_CA", ""),
            patch.object(database, "DB_SSL_VERIFY", ""),
            patch.object(database, "DB_SSL_DISABLED", ""),
        ):
            cfg = database._build_db_config(include_database=True)

        self.assertEqual(cfg["ssl_ca"], certifi.where())
        self.assertTrue(cfg["ssl_verify_cert"])
        self.assertTrue(cfg["ssl_verify_identity"])
        self.assertNotIn("ssl_disabled", cfg)
        self.assertEqual(cfg["database"], database.DB_NAME)

    def test_tidb_cloud_preserves_custom_ssl_ca(self):
        with (
            patch.object(database, "DB_HOST", "gateway01.us-west-2.prod.aws.tidbcloud.com"),
            patch.object(database, "DB_PORT", 4000),
            patch.object(database, "DB_SSL_CA", "/custom/certs/tidb-ca.pem"),
            patch.object(database, "DB_SSL_VERIFY", ""),
            patch.object(database, "DB_SSL_DISABLED", ""),
        ):
            cfg = database._build_db_config(include_database=False)

        self.assertEqual(cfg["ssl_ca"], "/custom/certs/tidb-ca.pem")
        self.assertTrue(cfg["ssl_verify_cert"])
        self.assertTrue(cfg["ssl_verify_identity"])
        self.assertNotIn("ssl_disabled", cfg)
        self.assertNotIn("database", cfg)

    def test_tidb_cloud_never_disables_tls_or_verification(self):
        with (
            patch.object(database, "DB_HOST", "gateway01.eu-central-1.prod.aws.tidbcloud.com"),
            patch.object(database, "DB_PORT", 4000),
            patch.object(database, "DB_SSL_CA", ""),
            patch.object(database, "DB_SSL_VERIFY", "false"),
            patch.object(database, "DB_SSL_DISABLED", "true"),
        ):
            cfg = database._build_db_config()

        self.assertEqual(cfg["ssl_ca"], certifi.where())
        self.assertTrue(cfg["ssl_verify_cert"])
        self.assertTrue(cfg["ssl_verify_identity"])
        self.assertNotIn("ssl_disabled", cfg)

    def test_remote_port_4000_treated_as_tidb_cloud(self):
        with (
            patch.object(database, "DB_HOST", "db.kadaimate.internal"),
            patch.object(database, "DB_PORT", 4000),
            patch.object(database, "DB_SSL_CA", ""),
            patch.object(database, "DB_SSL_VERIFY", ""),
            patch.object(database, "DB_SSL_DISABLED", "yes"),
        ):
            cfg = database._build_db_config()

        self.assertEqual(cfg["ssl_ca"], certifi.where())
        self.assertTrue(cfg["ssl_verify_cert"])
        self.assertTrue(cfg["ssl_verify_identity"])
        self.assertNotIn("ssl_disabled", cfg)

    def test_local_mysql_preserves_non_ssl_default(self):
        with (
            patch.object(database, "DB_HOST", "localhost"),
            patch.object(database, "DB_PORT", 3306),
            patch.object(database, "DB_SSL_CA", ""),
            patch.object(database, "DB_SSL_VERIFY", ""),
            patch.object(database, "DB_SSL_DISABLED", ""),
        ):
            cfg = database._build_db_config()

        for key in ("ssl_ca", "ssl_verify_cert", "ssl_verify_identity", "ssl_disabled"):
            self.assertNotIn(key, cfg)

    def test_local_port_4000_preserves_local_dev_behavior(self):
        with (
            patch.object(database, "DB_HOST", "127.0.0.1"),
            patch.object(database, "DB_PORT", 4000),
            patch.object(database, "DB_SSL_CA", ""),
            patch.object(database, "DB_SSL_VERIFY", ""),
            patch.object(database, "DB_SSL_DISABLED", ""),
        ):
            cfg = database._build_db_config()

        self.assertFalse(database._is_tidb_cloud("127.0.0.1", 4000))
        self.assertNotIn("ssl_ca", cfg)
        self.assertNotIn("ssl_verify_cert", cfg)

    def test_local_mysql_allows_ssl_disabled_when_explicit(self):
        with (
            patch.object(database, "DB_HOST", "localhost"),
            patch.object(database, "DB_PORT", 3306),
            patch.object(database, "DB_SSL_CA", ""),
            patch.object(database, "DB_SSL_VERIFY", ""),
            patch.object(database, "DB_SSL_DISABLED", "true"),
        ):
            cfg = database._build_db_config()

        self.assertTrue(cfg["ssl_disabled"])
        self.assertNotIn("ssl_ca", cfg)

    def test_generic_cloud_mysql_uses_certifi_when_verify_enabled_without_ca(self):
        with (
            patch.object(database, "DB_HOST", "mysql.example.com"),
            patch.object(database, "DB_PORT", 3306),
            patch.object(database, "DB_SSL_CA", ""),
            patch.object(database, "DB_SSL_VERIFY", "true"),
            patch.object(database, "DB_SSL_DISABLED", ""),
        ):
            cfg = database._build_db_config()

        self.assertEqual(cfg["ssl_ca"], certifi.where())
        self.assertTrue(cfg["ssl_verify_cert"])
        self.assertTrue(cfg["ssl_verify_identity"])

    def test_generic_cloud_mysql_preserves_custom_ca_and_verify(self):
        with (
            patch.object(database, "DB_HOST", "mysql.example.com"),
            patch.object(database, "DB_PORT", 3306),
            patch.object(database, "DB_SSL_CA", "/etc/ssl/certs/ca-certificates.crt"),
            patch.object(database, "DB_SSL_VERIFY", "true"),
            patch.object(database, "DB_SSL_DISABLED", ""),
        ):
            cfg = database._build_db_config()

        self.assertEqual(cfg["ssl_ca"], "/etc/ssl/certs/ca-certificates.crt")
        self.assertTrue(cfg["ssl_verify_cert"])
        self.assertTrue(cfg["ssl_verify_identity"])


if __name__ == "__main__":
    unittest.main()
