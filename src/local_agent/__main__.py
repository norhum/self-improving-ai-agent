from .transports.cli import run_cli


def main() -> None:
    """Run the package CLI entrypoint."""
    run_cli()


if __name__ == "__main__":
    main()
