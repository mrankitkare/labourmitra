"""Disabled legacy database repair utility. Use guarded migrations instead."""

def main():
    print("This legacy repair utility is disabled; no database connection was made.")
    return 2



if __name__ == "__main__":
    raise SystemExit(main())
