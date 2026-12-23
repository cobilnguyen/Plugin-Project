# Credits

360 Drop Reframer is free software, licensed under the GNU Lesser General Public License,
version 3 (`LICENSE`, in the tool's main folder), which adds to the GNU General Public License,
version 3 (`COPYING`, in this folder).

Copyright (C) 2026 Cobi Nguyen

## Acknowledgements

The reframing effect (`Program/resolve/DropReframer.fuse`) was written from scratch. Its controls and
picture follow the conventions of **Reframe360 Ultra** in KartaVR, and its output is checked
against it, so values copied from KartaVR give the same picture. With thanks to the authors of
Reframe360 and KartaVR:

- **Stefan Sietzen**, Reframe360
- **David Kohen**, Reframe360
- **Andrew Hazelden**, KartaVR and Reframe360 Ultra

No Reframe360 or KartaVR code is included.

## Software it uses

These are installed by `install.py` from the Python Package Index and are not part of this project:

- [NumPy](https://numpy.org), BSD licence
- [PyAV](https://github.com/PyAV-Org/PyAV), BSD licence, on Windows only. Its wheels bundle
  [FFmpeg](https://ffmpeg.org) libraries under the LGPL.

On macOS, audio is read with Apple's built-in `afconvert` and `afinfo`.
