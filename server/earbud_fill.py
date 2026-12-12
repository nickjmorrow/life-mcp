"""Fill the playlist 'Earbud' from the command line, for a caller with no connector (the voice server):

  earbud_fill.py "an artist or song"   ->  prints what music_earbud_fill returns

Exit 0 with the result on stdout; 1 with "error: ..." when Music or Apple Music refuses; 2 for bad arguments.
"""

import asyncio
import sys

from fastmcp.exceptions import ToolError

import music_lib_mcp

MAX_QUERY = 200


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not argv[1].strip():
        print('usage: earbud_fill.py "<what to search Apple Music for>"', file=sys.stderr)
        return 2
    try:
        print(asyncio.run(music_lib_mcp.earbud_fill(argv[1].strip()[:MAX_QUERY])))
    except ToolError as e:
        print(f"error: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
