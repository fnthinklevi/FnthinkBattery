# Inno Setup language files

The installer offers every language in `fnthink/i18n.py`. Inno Setup 6.7.4
already ships English, French, Spanish, Brazilian Portuguese, Polish, Japanese,
Ukrainian and Russian; the files here fill the gaps:

- `ChineseSimplified.isl`, `ChineseTraditional.isl`: official Inno Setup 6.5.0+
  translations from the upstream `jrsoftware/issrc` repository
  (`Files/Languages/`), downloaded 2026-12-05 and kept unchanged.
- `Kazakh.islu`: the upstream unofficial Inno Setup 5.5.0+ translation by
  Dauren Sarsenov, downloaded 2026-12-05 and kept unchanged. It is an `.islu`
  file because Inno does not ship a built-in Kazakh translation.

Sources:

- <https://github.com/jrsoftware/issrc/tree/main/Files/Languages>
- <https://jrsoftware.org/files/istrans/>

The files are data for the pinned Inno Setup compiler only; they are not part
of the FnthinkBattery runtime.
