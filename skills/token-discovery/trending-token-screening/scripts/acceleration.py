"""Flag USD volume at least three times the disjoint baseline with a positive return."""
from anomaly_rules import acceleration as evaluate
from method_runner import main


if __name__ == "__main__":
    main({"acceleration": evaluate})
