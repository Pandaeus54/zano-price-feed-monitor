"""Allow `python -m zano_price_feed_monitor` to run the CLI."""

import sys

from zano_price_feed_monitor.cli import main

if __name__ == "__main__":
    sys.exit(main())
