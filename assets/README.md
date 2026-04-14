# assets/

Place a 1024×1024 PNG at `assets/icon.png` before running `../build.sh`.
The build script converts it to `icon.icns` via macOS `iconutil`.

A placeholder yellow square can be generated with:

```bash
python3 -c "from PIL import Image; Image.new('RGB',(1024,1024),(254,229,0)).save('assets/icon.png')"
```
