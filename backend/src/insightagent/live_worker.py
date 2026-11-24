"""Launcher cũ cho PostgreSQL worker; không sao chép executor hoặc SQL policy."""
from insightagent.database.postgres.worker import main

if __name__ == "__main__":
    main()
