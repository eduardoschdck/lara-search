import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from lara_search.__main__ import principal

    sys.exit(principal())
