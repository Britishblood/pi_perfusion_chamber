from math import isfinite
from src.pump import Pump, validate_duty, validate_frequency
from time import sleep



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


def test_step(frequency=20, duty_cycle=50, duration=10):
    """STEP ohne angeschlossenen Treiber messen. Angaben in Hz, Prozent und Sekunden."""
    validate_frequency(frequency)
    validate_duty(duty_cycle)
    if not isfinite(duration) or duration <= 0:
        raise ValueError("Die Dauer muss positiv und endlich sein.")
    with Pump(id=1) as pump:
        print(f"GPIO18, Pin 12: {frequency:g} Hz, {duty_cycle:g} %, "
              f"{duration:g} s. ENBL HIGH, SLP LOW.", flush=True)
        pump.step_pin.start(frequency, duty_cycle)
        sleep(duration)
    print("PWM beendet.")
    return 0
