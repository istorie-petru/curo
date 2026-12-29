# Third-party notices

Curo is AGPL-3.0 (see `LICENSE`). It ships or uses the following under their own licences. Vendored front-end files have their own
`NOTICE.md` next to them (`webapp/src/static/notebook/vendor`, `webapp/src/static/foliate`).

## pillow-heif

Installed with Curo for HEIC and HEIF pictures from phones; Curo runs without it. BSD-3-Clause. Its wheels bundle libheif
(LGPL-3.0), libde265 (LGPL-3.0) and x265 (GPL-2.0-or-later); their sources and licences are listed at
https://github.com/bigcat88/pillow_heif and in each wheel's `licenses` folder.

## Pyphen

Breaks words in Documents' paper preview where the printed PDF may break them (`webapp/src/plugins/documents/texign/hyphens.py`; the preview runs without
it). Pyphen is GPL-2.0-or-later, LGPL-2.1-or-later or MPL-1.1 (https://github.com/Kozea/Pyphen); the hyphenation dictionaries it bundles
come from LibreOffice and carry their own licences in the package's `dictionaries` folder.

## Latin letters for Curosound

`src/music_latin.py` reads Japanese with cutlet (MIT) and fugashi (MIT, BSD-3-Clause) over the UniDic dictionary in unidic-lite
(dictionary BSD, by the UniDic Consortium), Korean with koroman (MIT) and Chinese with pypinyin (MIT).
