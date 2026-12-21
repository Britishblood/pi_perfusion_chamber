from src.pump import Pump, validate_duty
from time import sleep
import argparse


def test_gpio(loopback=False):
    """Nur ohne Treiber. Optionale Prüfbrücken jeweils über 10 kOhm."""
    print("DRV8834 abklemmen! Masse des Oszis an Pin 14 (GND).")
    if loopback:
        print("Physische Pins 13–11 und 16–15 jeweils über 10 kΩ verbinden.")
    if input("Treiber abgetrennt und Aufbau geprüft? [ja/N] ").strip().lower() != "ja":
        return 1
    errors = []
    with Pump(id=1) as pump:
        def hold(label):
            print(f"  5 s | Soll: {label}", flush=True)
            sleep(0.1)
            if loopback:
                if pump.fault_pin.is_active != pump.enable_pin.is_active:
                    errors.append(f"{label}: FLT folgt ENBL nicht")
                if pump.microstepping in (4, 32):
                    if pump.m0_pin.value != pump.m1_pin.value:
                        errors.append(f"{label}: M0 folgt M1 nicht")
            sleep(4.9)

        input("ENBL an Pin 13 messen. Enter zum Start ...")
        hold("ENBL HIGH")
        pump.enable_pin.on()
        hold("ENBL LOW")
        pump.enable_pin.off()
        hold("ENBL HIGH")

        input("SLP an Pin 18 messen. Enter zum Start ...")
        hold("SLP LOW")
        pump.sleep_pin.off()
        hold("SLP HIGH")
        pump.sleep_pin.on()
        hold("SLP LOW")

        input("M0 an Pin 15 messen. Enter zum Start ...")
        for mode, level in [(1, "LOW"), (2, "HIGH"), (4, "High-Z, M1 LOW"),
                            (32, "High-Z, M1 HIGH"), (1, "LOW")]:
            pump.set_microstepping(mode)
            hold(f"M0 {level}")

        input("M1 an Pin 16 messen. Enter zum Start ...")
        for mode, level in [(1, "LOW"), (8, "HIGH"), (1, "LOW")]:
            pump.set_microstepping(mode)
            hold(f"M1 {level}")

    if errors:
        print(*errors, sep="\n")
        return 1
    if loopback:
        print("FLT und M0-Rücklesung plausibel. Prüfbrücken vor Treiberanschluss entfernen.")
    else:
        print("Messfolge beendet. FLT und High-Z ohne Prüfbrücken nicht verifiziert.")
    return 0

def run_test():
    parser = argparse.ArgumentParser(description="Pi 3 B ohne angeschlossenen DRV8834")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--test-step", action="store_true", help="20 Hz für 10 s")
    group.add_argument("--test-gpio", action="store_true", help="Geführter GPIO-Test")
    parser.add_argument("--loopback", action="store_true",
                        help="Zusätzlich FLT und M0 über zwei 10-kΩ-Prüfbrücken prüfen")
    parser.add_argument("--duty-cycle", type=float, metavar="PERCENT",
                        help="STEP-Tastgrad in Prozent (0.1–99.9, Standard 50)")
    args = parser.parse_args()


    if args.duty_cycle is not None:
        if not args.test_step:
            parser.error("--duty-cycle erfordert --test-step")
        try:
            validate_duty(args.duty_cycle)
        except ValueError as exc:
            parser.error(str(exc))
    else:
        args.duty_cycle = 50.0

    if args.loopback and not args.test_gpio:
        parser.error("--loopback erfordert --test-gpio")
    try:
        if args.test_gpio:
            raise SystemExit(test_gpio(args.loopback))
        elif args.test_step:
            with Pump(id=1) as pump:
                print("GPIO18, Pin 12: 20 Hz, {args.duty_cycle:g} %, 10 s. ENBL HIGH, SLP LOW.")
                pump.step_pin.start(20, args.duty_cycle)
                sleep(10)
            print("PWM beendet.")
        else:
            parser.print_help()
    except (KeyboardInterrupt, EOFError):
        print("\nTest abgebrochen.")
        raise SystemExit(130)