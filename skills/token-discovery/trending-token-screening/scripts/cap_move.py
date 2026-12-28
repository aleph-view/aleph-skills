"""Apply market-cap tiers to the signed return of the measured window."""
from anomaly_rules import cap_move as evaluate
from method_runner import main


if __name__ == "__main__":
    main({"cap_move": evaluate})
