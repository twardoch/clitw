---
this_file: issues/clianything-drift.md
---

# CLI-Anything skill drift

[Upstream tree](https://github.com/HKUDS/CLI-Anything/tree/34f519533bc175d2fe287ab8316b0dd99bb9cc43) at `34f519533bc175d2fe287ab8316b0dd99bb9cc43`. Reproduce with
`uv run python scripts/importers/clianything.py vendor/CLI-Anything`.

The 79 harness entries include 11 without a local agent-harness directory.
These are openwebui, ueatelier, clibrowser, ve-twini, stata, inkstitch, hacker-feeds-cli, tinyfish, meerk40t, palmier, magnific. External sources and PyPI can still exist.

The root LICENSE says Apache-2.0. Several package classifiers state MIT,
including GIMP, and others state GPLv3. The catalog records package declarations
where available, then the repository licence for local code. NOASSERTION
means the external licence is unknown. Please clarify the conflicting terms.

## Different or missing Git blobs

The following 49 pairs differ byte for byte or lack one copy.
For GIMP even the YAML name formatting differs. Please synchronise the
canonical and packaged files so installations receive the same instructions.

| Harness           | Canonical                                      | Packaged source                                                                |
| ----------------- | ---------------------------------------------- | ------------------------------------------------------------------------------ |
| jumpserver        | skills/cli-anything-jumpserver/SKILL.md        | jumpserver/agent-harness/cli_anything/jumpserver/skills/SKILL.md               |
| wiremock          | skills/cli-anything-wiremock/SKILL.md          | wiremock/agent-harness/cli_anything/wiremock/skills/SKILL.md                   |
| nslogger          | skills/cli-anything-nslogger/SKILL.md          | nslogger/agent-harness/cli_anything/nslogger/skills/SKILL.md                   |
| anygen            | skills/cli-anything-anygen/SKILL.md            | anygen/agent-harness/cli_anything/anygen/skills/SKILL.md                       |
| adguardhome       | skills/cli-anything-adguardhome/SKILL.md       | adguardhome/agent-harness/cli_anything/adguardhome/skills/SKILL.md             |
| audacity          | skills/cli-anything-audacity/SKILL.md          | audacity/agent-harness/cli_anything/audacity/skills/SKILL.md                   |
| blender           | skills/cli-anything-blender/SKILL.md           | blender/agent-harness/cli_anything/blender/skills/SKILL.md                     |
| web-yu-pri        | skills/cli-anything-web-yu-pri/SKILL.md        | web-yu-pri/agent-harness/cli_anything/web_yu_pri/skills/SKILL.md               |
| comfyui           | skills/cli-anything-comfyui/SKILL.md           | comfyui/agent-harness/cli_anything/comfyui/skills/SKILL.md                     |
| drawio            | skills/cli-anything-drawio/SKILL.md            | drawio/agent-harness/cli_anything/drawio/skills/SKILL.md                       |
| eth2-quickstart   | skills/cli-anything-eth2-quickstart/SKILL.md   | eth2-quickstart/agent-harness/cli_anything/eth2_quickstart/skills/SKILL.md     |
| gimp              | skills/cli-anything-gimp/SKILL.md              | gimp/agent-harness/cli_anything/gimp/skills/SKILL.md                           |
| inkscape          | skills/cli-anything-inkscape/SKILL.md          | inkscape/agent-harness/cli_anything/inkscape/skills/SKILL.md                   |
| kdenlive          | skills/cli-anything-kdenlive/SKILL.md          | kdenlive/agent-harness/cli_anything/kdenlive/skills/SKILL.md                   |
| calibre           | skills/cli-anything-calibre/SKILL.md           | calibre/agent-harness/cli_anything/calibre/skills/SKILL.md                     |
| libreoffice       | skills/cli-anything-libreoffice/SKILL.md       | libreoffice/agent-harness/cli_anything/libreoffice/skills/SKILL.md             |
| lldb              | skills/cli-anything-lldb/SKILL.md              | lldb/agent-harness/cli_anything/lldb/skills/SKILL.md                           |
| zotero            | skills/cli-anything-zotero/SKILL.md            | zotero/agent-harness/cli_anything/zotero/skills/SKILL.md                       |
| mubu              | skills/cli-anything-mubu/SKILL.md              | mubu/agent-harness/cli_anything/mubu/skills/SKILL.md                           |
| mermaid           | skills/cli-anything-mermaid/SKILL.md           | mermaid/agent-harness/cli_anything/mermaid/skills/SKILL.md                     |
| notebooklm        | skills/cli-anything-notebooklm/SKILL.md        | notebooklm/agent-harness/cli_anything/notebooklm/skills/SKILL.md               |
| ollama            | skills/cli-anything-ollama/SKILL.md            | ollama/agent-harness/cli_anything/ollama/skills/SKILL.md                       |
| obs-studio        | skills/cli-anything-obs-studio/SKILL.md        | obs-studio/agent-harness/cli_anything/obs_studio/skills/SKILL.md               |
| openscreen        | skills/cli-anything-openscreen/SKILL.md        | openscreen/agent-harness/cli_anything/openscreen/skills/SKILL.md               |
| zoom              | skills/cli-anything-zoom/SKILL.md              | zoom/agent-harness/cli_anything/zoom/skills/SKILL.md                           |
| novita            | skills/cli-anything-novita/SKILL.md            | novita/agent-harness/cli_anything/novita/skills/SKILL.md                       |
| seaclip           | skills/cli-anything-seaclip/SKILL.md           | seaclip/agent-harness/cli_anything/seaclip/skills/SKILL.md                     |
| pm2               | skills/cli-anything-pm2/SKILL.md               | pm2/agent-harness/cli_anything/pm2/skills/SKILL.md                             |
| qgis              | skills/cli-anything-qgis/SKILL.md              | QGIS/agent-harness/cli_anything/qgis/skills/SKILL.md                           |
| chromadb          | skills/cli-anything-chromadb/SKILL.md          | chromadb/agent-harness/cli_anything/chromadb/skills/SKILL.md                   |
| musescore         | skills/cli-anything-musescore/SKILL.md         | musescore/agent-harness/cli_anything/musescore/skills/SKILL.md                 |
| sketch            | missing                                        | missing                                                                        |
| slay_the_spire_ii | skills/cli-anything-slay-the-spire-ii/SKILL.md | slay_the_spire_ii/agent-harness/cli_anything/slay_the_spire_ii/skills/SKILL.md |
| rms               | skills/cli-anything-rms/SKILL.md               | rms/agent-harness/cli_anything/rms/skills/SKILL.md                             |
| renderdoc         | skills/cli-anything-renderdoc/SKILL.md         | renderdoc/agent-harness/cli_anything/renderdoc/skills/SKILL.md                 |
| nsight-graphics   | skills/cli-anything-nsight-graphics/SKILL.md   | nsight-graphics/agent-harness/cli_anything/nsight_graphics/skills/SKILL.md     |
| videocaptioner    | skills/cli-anything-videocaptioner/SKILL.md    | videocaptioner/agent-harness/cli_anything/videocaptioner/skills/SKILL.md       |
| intelwatch        | skills/cli-anything-intelwatch/SKILL.md        | intelwatch/agent-harness/cli_anything/intelwatch/skills/SKILL.md               |
| dify-workflow     | skills/cli-anything-dify-workflow/SKILL.md     | dify-workflow/agent-harness/cli_anything/dify_workflow/skills/SKILL.md         |
| n8n               | skills/cli-anything-n8n/SKILL.md               | n8n/agent-harness/cli_anything/n8n/skills/SKILL.md                             |
| obsidian          | skills/cli-anything-obsidian/SKILL.md          | obsidian/agent-harness/cli_anything/obsidian/skills/SKILL.md                   |
| safari            | skills/cli-anything-safari/SKILL.md            | safari/agent-harness/cli_anything/safari/skills/SKILL.md                       |
| macrocli          | skills/cli-anything-macrocli/SKILL.md          | macrocli/agent-harness/cli_anything/macrocli/skills/SKILL.md                   |
| quietshrink       | skills/cli-anything-quietshrink/SKILL.md       | quietshrink/agent-harness/cli_anything/quietshrink/skills/SKILL.md             |
| mailchimp         | skills/cli-anything-mailchimp/SKILL.md         | mailchimp/agent-harness/cli_anything/mailchimp/skills/SKILL.md                 |
| 3mf               | skills/cli-anything-threemf/SKILL.md           | 3MF/agent-harness/cli_anything/threemf/skills/SKILL.md                         |
| minimax           | skills/cli-anything-minimax/SKILL.md           | minimax/agent-harness/cli_anything/minimax/skills/SKILL.md                     |
| siyuan            | skills/cli-anything-siyuan/SKILL.md            | siyuan/agent-harness/cli_anything/siyuan/skills/SKILL.md                       |
| live2d            | skills/cli-anything-live2d/SKILL.md            | live2d/agent-harness/cli_anything/live2d/skills/SKILL.md                       |
