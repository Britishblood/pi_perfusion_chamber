"""Pi 3 B und Pololu DRV8834. Testmodi nur mit abgetrenntem Treiber."""
import argparse
from math import isfinite
import sys

from src.pump import MODES, Pump, validate_duty, validate_frequency
from tests.tests import test_gpio, test_step


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--run", action="store_true", help="Motor zeitgesteuert aktivieren")
    group.add_argument("--test-step", action="store_true", help="STEP ohne Treiber prüfen")
    group.add_argument("--test-gpio", action="store_true", help="GPIOs ohne Treiber prüfen")
    parser.add_argument("--loopback", action="store_true", help="Nur für --test-gpio")
    parser.add_argument("--frequency", type=float, help="1–1500 Hz, Standard 1 bei --run, 20 bei --test-step")
    parser.add_argument("--duration", type=float, help="Sekunden, bei --run erforderlich, sonst 10")
    parser.add_argument("--duty-cycle", type=float, help="0.1–99.9 Prozent, Standard 50")
    parser.add_argument("--microstepping", type=int, choices=sorted(MODES), help="Nur --run, Standard 1")
    args = parser.parse_args(argv)
    if args.loopback and not args.test_gpio:
        parser.error("--loopback erfordert --test-gpio")
    if args.microstepping is not None and not args.run:
        parser.error("--microstepping erfordert --run")
    if args.run and args.duration is None:
        parser.error("--run erfordert --duration in Sekunden")
    if not (args.run or args.test_step):
        if any(v is not None for v in (args.frequency, args.duration, args.duty_cycle)):
            parser.error("Zeit- und PWM-Optionen erfordern --run oder --test-step")
        if not args.test_gpio:
            parser.print_help()
            return 0

    hz = args.frequency if args.frequency is not None else (1 if args.run else 20)
    duty = args.duty_cycle if args.duty_cycle is not None else 50
    seconds = args.duration if args.duration is not None else 10
    mode = args.microstepping or 1
    try:
        validate_frequency(hz)
        validate_duty(duty)
    except ValueError as exc:
        parser.error(str(exc))
    if not isfinite(seconds) or seconds <= 0:
        parser.error("Dauer muss positiv und endlich sein.")

    try:
        if args.test_gpio:
            return test_gpio(loopback=args.loopback)
        if args.test_step:
            return test_step(frequency=hz, duty_cycle=duty, duration=seconds)
        if args.run:
            with Pump(id=1) as pump:
                print(f"Pumpenlauf: {seconds:g} s, {hz:g} Hz, {duty:g} %, 1/{mode} Schritt", flush=True)
                pump.run(seconds, hz, duty, mode)
            print("Pumpenlauf beendet.")
        return 0
    except (KeyboardInterrupt, EOFError):
        print("\nAbgebrochen.")
        return 130
    except (RuntimeError, OSError) as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
