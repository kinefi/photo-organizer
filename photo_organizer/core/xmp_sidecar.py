import logging
import os
from pathlib import Path
from xml.dom import minidom
from xml.parsers.expat import ExpatError

from photo_organizer.utils.win_paths import to_extended_path

logger = logging.getLogger(__name__)

RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
XMP_BASIC_NS = "http://ns.adobe.com/xap/1.0/"
DC_NS = "http://purl.org/dc/elements/1.1/"
XMLNS_NS = "http://www.w3.org/2000/xmlns/"

_EMPTY_XMP = (
    '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
    f'<rdf:RDF xmlns:rdf="{RDF_NS}"><rdf:Description rdf:about=""/></rdf:RDF>'
    "</x:xmpmeta>"
)


def get_xmp_sidecar_path(photo_path: str | Path) -> Path:
    """
    Return the sidecar path: Adobe `name.xmp`, or Darktable style
    `name.ext.xmp` when only that one exists.
    """
    p = Path(photo_path)
    adobe = p.with_suffix(".xmp")
    darktable = p.with_name(p.name + ".xmp")
    if not os.path.exists(to_extended_path(adobe)) and os.path.exists(to_extended_path(darktable)):
        return darktable
    return adobe


def _descriptions(doc: minidom.Document) -> list[minidom.Element]:
    return [
        node
        for rdf in doc.getElementsByTagNameNS(RDF_NS, "RDF")
        for node in rdf.childNodes
        if node.nodeType == node.ELEMENT_NODE
        and node.namespaceURI == RDF_NS
        and node.localName == "Description"
    ]


def _children(node: minidom.Element, namespace: str, name: str) -> list[minidom.Element]:
    return [
        child
        for child in node.childNodes
        if child.nodeType == child.ELEMENT_NODE
        and child.namespaceURI == namespace
        and child.localName == name
    ]


def _text(node: minidom.Element) -> str:
    return "".join(c.data for c in node.childNodes if c.nodeType == c.TEXT_NODE).strip()


def read_xmp_sidecar(photo_path: str | Path) -> dict:
    """
    Read the star rating (-1..5), color label (Label) and keywords
    (dc:subject) from an existing .xmp sidecar.
    """
    result = {"rating": 0, "label": "", "tags": []}
    ext_xmp = to_extended_path(get_xmp_sidecar_path(photo_path))

    if not os.path.exists(ext_xmp):
        return result

    try:
        for desc in _descriptions(minidom.parse(ext_xmp)):
            for key, name in (("rating", "Rating"), ("label", "Label")):
                value = desc.getAttributeNS(XMP_BASIC_NS, name)
                if not value:
                    value = next((_text(e) for e in _children(desc, XMP_BASIC_NS, name)), "")
                if value:
                    result[key] = int(float(value)) if key == "rating" else value
            for subject in _children(desc, DC_NS, "subject"):
                result["tags"] += [
                    _text(li) for li in subject.getElementsByTagNameNS(RDF_NS, "li") if _text(li)
                ]
    except (OSError, ExpatError, ValueError, TypeError) as exc:
        logger.debug("Failed to parse XMP sidecar %s: %s", ext_xmp, exc)

    return result


def write_xmp_sidecar(
    photo_path: str | Path,
    rating: int | None = None,
    label: str | None = None,
    tags: list[str] | None = None,
) -> Path:
    """
    Create or update an XMP sidecar. Only the given fields change; everything else,
    such as Lightroom/Darktable develop settings, is preserved. None = leave as is.
    rating: -1 (Rejected), 0 (Unrated), 1..5 (Stars)
    Raises ValueError rather than overwriting an unreadable sidecar.
    """
    xmp_path = get_xmp_sidecar_path(photo_path)
    ext_xmp = to_extended_path(xmp_path)

    if os.path.exists(ext_xmp):
        try:
            doc = minidom.parse(ext_xmp)
        except (OSError, ExpatError) as e:
            raise ValueError(
                f"Existing XMP is unreadable and was not changed: {xmp_path} ({e})"
            ) from e
        if not _descriptions(doc):
            raise ValueError(f"XMP has no rdf:Description and was not changed: {xmp_path}")
    else:
        doc = minidom.parseString(_EMPTY_XMP)
        rating = 0 if rating is None else rating

    descriptions = _descriptions(doc)
    target = descriptions[0]

    def _clear(namespace: str, name: str) -> None:
        for desc in descriptions:
            if desc.hasAttributeNS(namespace, name):
                desc.removeAttributeNS(namespace, name)
            for child in _children(desc, namespace, name):
                desc.removeChild(child)

    def _set_attr(name: str, value: str) -> None:
        target.setAttributeNS(XMLNS_NS, "xmlns:xmp", XMP_BASIC_NS)
        target.setAttributeNS(XMP_BASIC_NS, f"xmp:{name}", value)

    if rating is not None:
        _clear(XMP_BASIC_NS, "Rating")
        _set_attr("Rating", str(max(-1, min(5, int(rating)))))
    if label is not None:
        _clear(XMP_BASIC_NS, "Label")
        if label.strip():
            _set_attr("Label", label.strip())
    if tags is not None:
        _clear(DC_NS, "subject")
        clean = [t.strip() for t in tags if t.strip()]
        if clean:
            rdf = f"{target.prefix}:" if target.prefix else ""
            subject = doc.createElementNS(DC_NS, "dc:subject")
            subject.setAttributeNS(XMLNS_NS, "xmlns:dc", DC_NS)
            bag = doc.createElementNS(RDF_NS, f"{rdf}Bag")
            for tag in clean:
                li = doc.createElementNS(RDF_NS, f"{rdf}li")
                li.appendChild(doc.createTextNode(tag))
                bag.appendChild(li)
            subject.appendChild(bag)
            target.appendChild(subject)

    tmp_path = ext_xmp + ".tmp"
    with open(tmp_path, "wb") as f:
        f.write(doc.toxml(encoding="utf-8"))
    os.replace(tmp_path, ext_xmp)

    return xmp_path
