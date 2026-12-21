"""Kommandozeile für die Hardwaretests am Raspberry Pi."""
import argparse
from math import isfinite

from src.pump import validate_duty, validate_frequency
from tests.tests import test_gpio, test_step


def main(argv=None):
    parser = argparse.ArgumentParser(description="Pi 3 B ohne angeschlossenen DRV8834")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--test-step", action="store_true", help="STEP-Signal messen")
    group.add_argument("--test-gpio", action="store_true", help="Geführter GPIO-Test")
    parser.add_argument("--loopback", action="store_true",
                        help="FLT und M0 mit zwei 10-kΩ-Prüfbrücken prüfen")
    parser.add_argument("--frequency", type=float, metavar="HZ",
                        help="STEP-Frequenz von 1 bis 200 Hz (Standard 20)")
    parser.add_argument("--duty-cycle", type=float, metavar="PERCENT",
                        help="Tastgrad von 0.1 bis 99.9 Prozent (Standard 50)")
    parser.add_argument("--duration", type=float, metavar="SECONDS",
                        help="Dauer des STEP-Tests in Sekunden (Standard 10)")
    args = parser.parse_args(argv)

    if args.loopback and not args.test_gpio:
        parser.error("--loopback erfordert --test-gpio")
    options = {name: value for name, value in vars(args).items()
               if name in ("frequency", "duty_cycle", "duration") and value is not None}
    if options and not args.test_step:
        parser.error("--frequency, --duty-cycle und --duration erfordern --test-step")
    try:
        if args.test_gpio:
            return test_gpio(loopback=args.loopback)
        if args.test_step:
            try:
                if "frequency" in options:
                    validate_frequency(args.frequency)
                if "duty_cycle" in options:
                    validate_duty(args.duty_cycle)
                if "duration" in options and (not isfinite(args.duration) or args.duration <= 0):
                    raise ValueError("Die Dauer muss positiv und endlich sein.")
            except ValueError as exc:
                parser.error(str(exc))
            return test_step(**options)
        parser.print_help()
        return 0
    except (KeyboardInterrupt, EOFError):
        print("\nTest abgebrochen.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
