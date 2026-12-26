"""Eigener Prozess fuer homr (Grafikkarte). Liest Bildpfade (JSON je Zeile) von stdin, antwortet mit JSON auf stdout.
Getrennt vom Arbeitsprozess, damit er bei der ersten Mausbewegung sofort beendet werden kann."""
import json
import os
import sys
import time
import traceback

aus = os.fdopen(os.dup(1), "w", encoding="utf-8")
os.dup2(2, 1)                                             # homr schreibt viel; stdout gehoert nur den Antworten


def main():
    import onnxruntime as ort
    ort.preload_dlls()
    import homr.main as hm
    from homr.main import ProcessingConfig, process_image
    from homr.music_xml_generator import XmlGeneratorArguments, generate_xml

    from PIL import Image

    import abdruck
    gpu = "CUDAExecutionProvider" in ort.get_available_providers()
    hm.download_weights(gpu, gpu, False)                  # beim ersten Mal; vorhandene Modelle bleiben
    cfg = ProcessingConfig(enable_debug=False, enable_cache=False, write_staff_positions=False, read_staff_positions=False,
                           selected_staff=-1, transformer_use_gpu=gpu, segnet_use_gpu=gpu, coreml_encoder=False, title_detection=False)
    arg = XmlGeneratorArguments(None, None, None)
    # homr gibt Zeilenlage, gedruckte Taktangaben und Schlussstriche nicht aus: beim Lesen mitschreiben
    lese, mit = hm.parse_staffs, {}

    def mitschreiben(debug, staffs, image, **kw):
        r = lese(debug, staffs, image, **kw)
        mit.update(systeme=list(staffs), stimmen=r, punkt=kw.get("page_to_input_image") or (lambda p: p))
        return r
    hm.parse_staffs = mitschreiben

    def zeilen(p):
        with Image.open(p) as im:
            z = abdruck.zeilen(mit["systeme"], mit["stimmen"], mit["punkt"], *im.size)
        neu = []                                          # Melodie ab jeder weiteren Zeile, falls dort ein Lied beginnt
        for k in range(1, len(z)):
            st = abdruck.ab_zeile(mit["stimmen"], k)
            if st:
                a = abdruck.aus_musicxml(generate_xml(arg, st, ""))
                neu.append(dict(z=k, mel=a["mel"], vorz=a["vorz"], takt=a["takt"]))
        return dict(zeilen=z, neu=neu)

    print(json.dumps(dict(bereit=True, gpu=gpu)), file=aus, flush=True)
    for zeile in sys.stdin:
        p, t = json.loads(zeile), time.time()
        try:
            mit.clear()
            r = dict(ok=True, abdruck=abdruck.aus_musicxml(process_image(p, cfg, arg)))
            try:
                r["abdruck"].update(zeilen(p))
            except Exception:                             # nur Zusatzangaben, die Noten sind trotzdem gelesen
                traceback.print_exc()
        except Exception as e:
            r = dict(ok=False, art=type(e).__name__, fehler=str(e)[:300])
            traceback.print_exc()
        r["sek"] = time.time() - t
        print(json.dumps(r), file=aus, flush=True)


main()
