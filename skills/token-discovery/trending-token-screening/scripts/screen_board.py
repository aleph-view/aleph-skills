"""Screen the supplied ranked pools with the three default admission rules."""
import acceleration
import cap_move
import turnover
from method_runner import main

METHODS = {module.__name__: module.evaluate for module in (turnover, acceleration, cap_move)}

if __name__ == "__main__":
    main(METHODS)
