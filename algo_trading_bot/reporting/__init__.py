"""
Reporting Module
================
Portfolio tracking, trade history, and P&L reports
"""

import sys
from pathlib import Path

# Handle imports for script vs module
if __name__ == '__main__' or '.reporting.' not in __name__:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from reporting.portfolio import PortfolioTracker
    from reporting.reports import ReportGenerator
else:
    from .portfolio import PortfolioTracker
    from .reports import ReportGenerator

__all__ = [
    "PortfolioTracker",
    "ReportGenerator"
]
