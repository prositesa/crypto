# P17-27 APC UPS over USB with the RouterOS smart protocol; /system/ups/monitor fields

- Plan line(s): .cache/p17-design/PLAN.md :1871
- Plan text: :1871 "APC UPS over USB with the RouterOS APC smart protocol, and the field names of /system/ups/monitor"
- Question: Does RouterOS 7.24 monitor an APC UPS over USB, and what fields does monitor return?
- Answer: Yes for APC units that speak APC "smart" signalling, over RS232 or USB; the ups.npk package must be installed. monitor fields: on-line, on-battery, runtime-left, battery-charge, battery-voltage, line-voltage, output-voltage, load, frequency, and, only when the UPS reports them, low-battery, replace-battery, overloaded-output, runtime-calibration-running, smart-boost-mode, transfer-cause. min-runtime and offline-time drive hibernation.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/system-information-and-utilities/ups/
    Quote: "works with APC UPS units that support “smart” signalling over serial RS232 or a USB connection"
- Date: 2026-10-23
- Verdict: VERIFIED (whether HIS model speaks smart signalling over USB is NOT WEB-VERIFIABLE until RS9)
- What it changes in the plan: RS9 uses the field names above and tolerates absent "only shown" fields. Q13: buy an APC model that supports smart signalling over USB; installing ups.npk is a step of RS9.
