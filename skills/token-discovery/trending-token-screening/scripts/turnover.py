"""Flag positive traded value and volume/valuation both ranked in the top 20%."""
from anomaly_rules import turnover as evaluate
from method_runner import main


if __name__ == "__main__":
    main({"turnover": evaluate})
