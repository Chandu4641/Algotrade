"""
Utils Module
===========
Logging and notification utilities
"""

import sys
from pathlib import Path

# Handle imports for script vs module
if __name__ == 'main__' or '.utils.' not in __name__:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from utils.logger import setup_logging
    from utils.notifications import NotificationManager
    from utils.database import Database, StateManager, get_database, DatabaseManager, get_db_manager
else:
    from .logger import setup_logging
    from .notifications import NotificationManager
    from .database import Database, StateManager, get_database, DatabaseManager, get_db_manager

__all__ = [
    "setup_logging",
    "NotificationManager",
    "Database",
    "StateManager",
    "get_database",
    "DatabaseManager",
    "get_db_manager"
]
