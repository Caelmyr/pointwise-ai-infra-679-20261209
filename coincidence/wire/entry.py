"""Run instrument commands from the terminal."""
import argparse
import sys

from coincidence.compute import MatchEngine
from coincidence.journal import Archive

from .codec import serve
from .service import dispatch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive')
    config = parser.parse_args()
    engine = MatchEngine()
    archive = Archive(config.archive)
    try:
        serve(sys.stdin.buffer, sys.stdout, lambda request: dispatch(request, archive, engine))
    finally:
        archive.close()
