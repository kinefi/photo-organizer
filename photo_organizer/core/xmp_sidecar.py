from pathlib import Path
from typing import Optional
import xml.etree.ElementTree as ET

from photo_organizer.utils.win_paths import to_extended_path

XMP_NS = "adobe:ns:meta/"
RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
XMP_BASIC_NS = "http://ns.adobe.com/xap/1.0/"
DC_NS = "http://purl.org/dc/elements/1.1/"

ET.register_namespace("x", XMP_NS)
ET.register_namespace("rdf", RDF_NS)
ET.register_namespace("xmp", XMP_BASIC_NS)
ET.register_namespace("dc", DC_NS)


def get_xmp_sidecar_path(photo_path: str | Path) -> Path:
    """Adobe Lightroom / Darktable uyumlu yan dosya yolunu (.xmp) döndürür."""
    p = Path(photo_path)
    return p.with_suffix(".xmp")


def read_xmp_sidecar(photo_path: str | Path) -> dict:
    """
    Mevcut .xmp yan dosyasından yıldız derecelendirmesi (Rating -1..5),
    renk etiketi (Label) ve anahtar kelimeleri (dc:subject) okur.
    """
    result = {"rating": 0, "label": "", "tags": []}
    xmp_path = get_xmp_sidecar_path(photo_path)
    ext_xmp = to_extended_path(xmp_path)

    if not Path(ext_xmp).exists():
        return result

    try:
        tree = ET.parse(ext_xmp)
        root = tree.getroot()
        desc = root.find(f".//{{{RDF_NS}}}Description")
        if desc is not None:
            rating_str = desc.attrib.get(f"{{{XMP_BASIC_NS}}}Rating")
            if rating_str is not None:
                result["rating"] = int(rating_str)
            label_str = desc.attrib.get(f"{{{XMP_BASIC_NS}}}Label")
            if label_str:
                result["label"] = label_str

            tags = [
                li.text.strip()
                for li in desc.findall(f".//{{{DC_NS}}}subject/{{{RDF_NS}}}Bag/{{{RDF_NS}}}li")
                if li.text and li.text.strip()
            ]
            result["tags"] = tags
    except Exception:
        pass

    return result


def write_xmp_sidecar(
    photo_path: str | Path,
    rating: Optional[int] = None,
    label: Optional[str] = None,
    tags: Optional[list[str]] = None,
) -> Path:
    """
    Orijinal görsel/RAW dosyasına dokunmadan tahribatsız XMP sidecar (.xmp) dosyası yazar/günceller.
    rating: -1 (Rejected), 0 (Unrated), 1..5 (Stars)
    """
    existing = read_xmp_sidecar(photo_path)
    final_rating = existing["rating"] if rating is None else max(-1, min(5, int(rating)))
    final_label = existing["label"] if label is None else label.strip()
    final_tags = existing["tags"] if tags is None else [t.strip() for t in tags if t.strip()]

    xmpmeta = ET.Element(f"{{{XMP_NS}}}xmpmeta")
    rdf = ET.SubElement(xmpmeta, f"{{{RDF_NS}}}RDF")
    desc_attrib = {
        f"{{{RDF_NS}}}about": "",
        f"{{{XMP_BASIC_NS}}}Rating": str(final_rating),
    }
    if final_label:
        desc_attrib[f"{{{XMP_BASIC_NS}}}Label"] = final_label

    desc = ET.SubElement(rdf, f"{{{RDF_NS}}}Description", attrib=desc_attrib)

    if final_tags:
        subject = ET.SubElement(desc, f"{{{DC_NS}}}subject")
        bag = ET.SubElement(subject, f"{{{RDF_NS}}}Bag")
        for tag in final_tags:
            li = ET.SubElement(bag, f"{{{RDF_NS}}}li")
            li.text = tag

    xmp_path = get_xmp_sidecar_path(photo_path)
    ext_xmp = to_extended_path(xmp_path)

    tree = ET.ElementTree(xmpmeta)
    ET.indent(tree, space="  ")
    with open(ext_xmp, "wb") as f:
        f.write(b'<?xml version="1.0" encoding="UTF-8"?>\n')
        tree.write(f, encoding="utf-8", xml_declaration=False)

    return xmp_path
