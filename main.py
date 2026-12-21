from src.pump import Pump
from time import sleep
import argparse


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-step", action="store_true",
                        help="Nur bei abgetrenntem DRV8834 verwenden.")
    args = parser.parse_args()
    if args.test_step:
        with Pump(id=1) as pump:
            print("GPIO18, Pin 12: 20 Hz, 50 %, 10 s. ENBL HIGH, SLP LOW.")
            pump.step_pin.start(20)
            sleep(10)
        print("PWM beendet.")
    else:
        parser.print_help()


if __name__ == '__main__':
    main()
