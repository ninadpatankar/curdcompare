# Security policy

This is an experimental local prototype; no production security certification. Do not open a public issue containing secrets, private data, exploit payloads or private system details. If GitHub private vulnerability reporting is available, use it; otherwise do not disclose sensitive details publicly. Synthetic minimal reproductions are preferred.

Supported scope: latest maintained source only; no guaranteed response SLA.

Input packets are limited to 1 MiB before UTF-8 decoding. Validation and file errors use fixed diagnostic text, without echoing caller-supplied filenames, JSON keys, values or terminal control characters. Reports deliberately contain supplied evidence; handle them as private. This is not a comprehensive resource budget or production security boundary.
