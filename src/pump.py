"""Pi 3 B, Pololu DRV8834. GPIO18 = PWM0, DIR offen. Nur eine Instanz."""
from gpiozero import DigitalInputDevice, DigitalOutputDevice, InputDevice
from contextlib import ExitStack
from math import isfinite
from pathlib import Path
from threading import RLock
from time import monotonic, sleep


PIN_FAULT = 17
PIN_STEP = 18 # via dtoverlay=pwm,pin=18,func=2
PIN_ENABLE = 27
PIN_M0 = 22
PIN_M1 = 23
PIN_SLEEP = 24

# M0, M1. None bedeutet Eingang ohne Pull-Widerstand.
'''
MO      M1      Schrittaufloesung
LOW     LOW     Vollschritt
HIGH    LOW     1/2
HIGH-Z  LOW     1/4
LOW     HIGH    1/8
HIGH    HIGH    1/16
HIGH-Z  HIGH    1/32
'''
MODES = {1: (0, 0),
         2: (1, 0),
         4: (None, 0),
         8: (0, 1),
         16: (1, 1),
         32: (None, 1)}



def validate_frequency(frequency):
    if not isfinite(frequency) or not 1 <= frequency <= 200:
        raise ValueError("STEP-Frequenz muss zwischen 1 und 200 Hz liegen.")

def validate_duty(percent):
    # Bei maximal 200 Hz bleiben mindestens 5 µs für beide Pegel.
    if not isfinite(percent) or not 0.1 <= percent <= 99.9:
        raise ValueError("Tastgrad muss zwischen 0.1 und 99.9 Prozent liegen.")

class HardwarePWM:
    """Reserviert ausschließlich einen zuvor freien PWM-Kanal."""
    def __init__(self, chip="/sys/class/pwm/pwmchip0"):
        self.chip = Path(chip)
        self.path = self.chip / "pwm0"
        if self.path.exists():
            raise RuntimeError(f"{self.path} bereits exportiert. Belegung prüfen.")
        (self.chip / "export").write_text("0")
        try:
            for _ in range(100):
                if (self.path / "enable").exists():
                    break
                sleep(0.01)
            self.write("enable", 0)
            self.write("duty_cycle", 0)
            self.write("period", 50_000_000)
            self.write("polarity", "normal")
        except BaseException:
            (self.chip / "unexport").write_text("0")
            raise


    def write(self, name, value):
        (self.path / name).write_text(str(value))

    def set_duty_cycle(self, percent):
        validate_duty(percent)
        self.write("duty_cycle", round(self.period_ns * percent / 100))

    def start(self, frequency, duty_cycle=50.0):
        validate_frequency(frequency)
        validate_duty(duty_cycle)
        period = round(1_000_000_000 / frequency)
        self.write("duty_cycle", 0)
        self.write("period", period)
        self.period_ns = period
        self.set_duty_cycle(duty_cycle)
        self.write("enable", 1)

    def stop(self):
        self.write("duty_cycle", 0)
        self.write("enable", 0)

    def close(self):
        try:
            self.stop()
        finally:
            (self.chip / "unexport").write_text("0")

class Pump:
    def __init__(self, id):
        self.id = id
        self._lock = RLock()
        self.running = False
        self._closed = False

        self.frequency = 20.0
        self._duty_cycle = 50.0

        self.microstepping = 1
        self.last_fault = None

        with ExitStack() as stack:
            self.sleep_pin = stack.enter_context(DigitalOutputDevice(
                PIN_SLEEP, active_high=False, initial_value=True))
            self.enable_pin = stack.enter_context(DigitalOutputDevice(
                PIN_ENABLE, active_high=False, initial_value=False))
            self.m0_pin = DigitalOutputDevice(PIN_M0, initial_value=False)
            stack.callback(lambda: self.m0_pin.close())
            self.m1_pin = stack.enter_context(DigitalOutputDevice(PIN_M1))
            self.fault_pin = stack.enter_context(DigitalInputDevice(
                PIN_FAULT, pull_up=None, active_state=False))
            self.step_pin = HardwarePWM()
            stack.callback(self.step_pin.close)
            self.fault_pin.when_activated = self.handle_fault
            self._resources = stack.pop_all()

    @property
    def duty_cycle(self):
        return self._duty_cycle

    def set_duty_cycle(self, percent: float):
        """Tastgrad in Prozent. Im Betrieb nur die HIGH-Zeit ändern."""
        with self._lock:
            self._check_open()
            validate_duty(percent)
            if self.running:
                try:
                    self.step_pin.set_duty_cycle(percent)
                except BaseException:
                    self.stop()
                    raise
            self._duty_cycle = percent

    def _check_open(self):
        if self._closed:
            raise RuntimeError("Pump ist bereits geschlossen.")

    def set_microstepping(self, step: int):
        with self._lock:
            self._check_open()
            if self.running:
                raise RuntimeError("Vor dem Moduswechsel stop() aufrufen.")
            if step not in MODES:
                raise ValueError("Erlaubt sind 1, 2, 4, 8, 16, 32.")
            m0, m1 = MODES[step]
            self.microstepping = None
            self.m0_pin.close()
            if m0 is None:
                self.m0_pin = InputDevice(PIN_M0, pull_up=None, active_state=True)
            else:
                self.m0_pin = DigitalOutputDevice(PIN_M0, initial_value=bool(m0))
            self.m1_pin.value = m1
            self.microstepping = step


    def set_frequency(self, frequency: float):
        """STEP-Impulse/s. 0 stoppt und behält den letzten positiven Sollwert."""
        with self._lock:
            self._check_open()
            if frequency == 0:
                self.stop()
                return
            validate_frequency(frequency)
            if not isfinite(frequency) or not 1 <= frequency <= 200:
                raise ValueError("Testbereich 1 bis 200 Hz, 0 zum Stoppen.")
            if self.running:
                try:
                    self.step_pin.start(frequency, self.duty_cycle)
                except BaseException:
                    self.stop()
                    raise
            self.frequency = frequency

    def start(self):
        with self._lock:
            self._check_open()

            if self.running:
                return

            if self.microstepping is None:
                raise RuntimeError("Mikroschrittmodus erneut setzen.")

            try:
                self.enable_pin.off()

                print("Treiber wird aufgeweckt...")
                self.sleep_pin.off()

                sleep(1.0)

                print(f"FLT nach Wake-up: {self.fault_pin.is_active}")

                if self.fault_pin.is_active:
                    self.last_fault = "FLT LOW beim Aufwecken"
                    raise RuntimeError(self.last_fault)

                print("Motorendstufen werden aktiviert...")

                self.running = True
                self.enable_pin.on()

                sleep(0.1)

                print(f"FLT nach Enable: {self.fault_pin.is_active}")

                if self.fault_pin.is_active:
                    self.last_fault = "FLT LOW beim Aktivieren"
                    raise RuntimeError(self.last_fault)

                print("PWM wird gestartet...")

                self.step_pin.start(
                    self.frequency,
                    self.duty_cycle
                )

                print("PWM gestartet.")

            except BaseException:
                self.stop()
                raise

    def stop(self):
        with self._lock:
            if self._closed:
                return
            self.running = False
            try:
                self.enable_pin.off()
            finally:
                try:
                    self.sleep_pin.on()  # SLP LOW
                finally:
                    self.step_pin.stop()

    def handle_fault(self):
        event_time = monotonic()
        fault_active = self.fault_pin.is_active

        print(
            f"FLT Callback | "
            f"Zeit: {event_time:.6f} | "
            f"Fault active: {fault_active} | "
            f"Running: {self.running}"
        )

        with self._lock:
            if self.running:
                self.last_fault = "FLT LOW im Betrieb"
                self.stop()
                print(f"Pumpe {self.id}: {self.last_fault}")


    def close(self):
        with self._lock:
            if self._closed:
                return
            try:
                self.stop()
            finally:
                self._closed = True
                self._resources.close()

    def run(self, run_time: float, frequency: float, duty_cycle: float = 50.0,
            microstepping: int = 1):
        """Zeitgesteuerter Lauf in Sekunden, Hz und Prozent, ohne Impulszählung."""
        if not isfinite(run_time) or run_time <= 0:
            raise ValueError("Laufzeit muss positiv und endlich sein.")
        validate_frequency(frequency)
        validate_duty(duty_cycle)
        with self._lock:
            self._check_open()
            if self.running:
                raise RuntimeError("Pumpe läuft bereits.")
            self.set_microstepping(microstepping)
            self.set_duty_cycle(duty_cycle)
            self.set_frequency(frequency)
            self.last_fault = None

        try:
            self.start()
            end = monotonic() + run_time
            while True:
                with self._lock:
                    if self.last_fault:
                        raise RuntimeError(self.last_fault)
                    if not self.running:
                        raise RuntimeError("Lauf vorzeitig gestoppt.")
                    if self.fault_pin.is_active:
                        self.last_fault = "FLT LOW im Betrieb"
                        raise RuntimeError(self.last_fault)
                    remaining = end - monotonic()
                    if remaining <= 0:
                        self.stop()
                        return
                sleep(min(remaining, 0.02))
        finally:
            if self.running:
                self.stop()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

