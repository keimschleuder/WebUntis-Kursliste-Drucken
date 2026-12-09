"""
WebUntis Evakuierungsliste
===========================

Installation:
    pip install webuntis tabulate reportlab pywin32
"""

from datetime import datetime, date
import os
import sys

import webuntis
import win32api
from tabulate import tabulate
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from login import SERVER, SCHOOL, USERNAME, PASSWORD, USERAGENT, DRUCKER

# jetzt = datetime.now()
# heute = date.today()
jetzt = datetime(2026, 12, 10, 10, 0)
heute = jetzt.date()
sicher = True

def formatiere_klassen(klassen):
    """Zeigt höchstens drei Klassennamen an und kürzt längere Listen."""
    klassennamen = [klasse.name for klasse in klassen]
    if len(klassennamen) > 3:
        return ", ".join(klassennamen[:3]) + ", ..."
    return ", ".join(klassennamen) or "-"

def hole_aktuelle_kurse():
    """Fragt bei WebUntis alle aktuell laufenden, nicht entfallenen Kurse ab."""
    global sicher

    session = webuntis.Session(
        server=SERVER,
        school=SCHOOL,
        username=USERNAME,
        password=PASSWORD,
        useragent=USERAGENT,
    ).login()

    gesehene_ids = set()
    zeilen = []

    try:
        alle_klassen = session.klassen()

        for klasse in alle_klassen:
            try:
                stundenplan = session.timetable(klasse=klasse, start=heute, end=heute)
            except Exception as e:
                print(f"Warnung: Stundenplan für Klasse {klasse.name} nicht abrufbar: {e}", file=sys.stderr)
                sicher = False
                continue

            for periode in stundenplan:
                # Bereits erfasste (klassenübergreifende) Kurse nicht doppelt aufnehmen
                if periode.id in gesehene_ids:
                    continue

                # Nur Kurse, die JETZT laufen
                if not (periode.start <= jetzt <= periode.end):
                    continue

                gesehene_ids.add(periode.id)

                lehrer = ", ".join(l.name for l in periode.teachers) or "-"
                klassen_namen = formatiere_klassen(periode.klassen)
                faecher = ", ".join(f.name for f in periode.subjects) or "-"
                raeume = ", ".join(r.name for r in periode.rooms) or "-"
                zeit = f"{periode.start.strftime('%H:%M')}-{periode.end.strftime('%H:%M')}"
                findet_statt = not periode.code == "cancelled"

                zeilen.append([lehrer, raeume, zeit, findet_statt, klassen_namen, faecher])
    finally:
        session.logout()

    # Nach Lehrer sortieren, damit man beim Abhaken schnell vorankommt
    zeilen.sort(key=lambda z: z[0])

    return zeilen

def send_mail(dateiname):
    '''Sendet die Datei per Mail an vordefinierte Nutzer'''
    dateipfad = os.path.abspath(dateiname)

    if not os.path.isfile(dateipfad):
        raise FileNotFoundError(f"PDF-Datei nicht gefunden: {dateipfad}")

    # TODO: 
    # Mailserver
    # Mailadresse
    # Empfaenger

def irl_print_pywin32(dateiname):
    """Druckt die PDF auf dem angegebenen Windows-Drucker."""
    dateipfad = os.path.abspath(dateiname)

    if not os.path.isfile(dateipfad):
        raise FileNotFoundError(f"PDF-Datei nicht gefunden: {dateipfad}")

    try:
        win32api.ShellExecute(
            0,
            "printto",
            dateipfad,
            f'"{DRUCKER}"',
            ".",
            0,
        )
    except Exception as e:
        raise RuntimeError(
            f"PDF konnte nicht auf '{DRUCKER}' gedruckt werden: {dateipfad}"
        ) from e

def pdf_out(zeilen):
    """Erzeugt eine druckfreundliche PDF-Datei und gibt deren Pfad zurück."""
    stand = jetzt.strftime("%d-%m-%Y_%H-%M-%S")
    dateiname = "evakuierungsliste_{}.pdf".format(stand)
    status = "OK" if sicher else "UNVOLLSTAENDIG"

    styles = getSampleStyleSheet()
    dokument = SimpleDocTemplate(
        dateiname,
        pagesize=A4,
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title="WebUntis Evakuierungsliste",
    )

    inhalt = [
        Paragraph("WEBUNTIS EVAKUIERUNGSLISTE", styles["Title"]),
        Paragraph(f"Datenstand: {stand} | Status: {status}", styles["Normal"]),
        Spacer(1, 6 * mm),
    ]

    kopf = ["Draussen", "Lehrer", "Raum", "Zeit", "Status", "Klasse(n)", "Fach"]
    tabelle = [kopf]
    entfall_zeilen = []
    for zeile in zeilen:
        if len(zeile) == 6:
            lehrer, raeume, zeit, findet_statt, klassen, faecher = zeile
        else:
            lehrer, klassen, faecher, raeume, zeit = zeile
            findet_statt = True

        tabelle.append([
            "",
            lehrer,
            raeume,
            zeit,
            "NORMAL" if findet_statt else "ENTFALL",
            klassen,
            faecher,
        ])
        if not findet_statt:
            entfall_zeilen.append(len(tabelle) - 1)

    if len(tabelle) == 1:
        tabelle.append(["", "Keine aktuell laufenden Kurse gefunden."] + [""] * 5)

    raster = Table(
        tabelle,
        repeatRows=1,
        colWidths=[18 * mm, 25 * mm, 25 * mm, 22 * mm, 25 * mm, 39 * mm, 32 * mm],
    )
    raster.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d9e2f3")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("ALIGN", (3, 1), (4, -1), "CENTER"),
        ("TEXTCOLOR", (4, 1), (4, -1), colors.black),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
        ("TOPPADDING", (0, 0), (-1, 0), 6),
    ]))
    for zeilen_index in entfall_zeilen:
        raster.setStyle(TableStyle([
            ("TEXTCOLOR", (4, zeilen_index), (4, zeilen_index), colors.red),
        ]))
    inhalt.extend([raster, Spacer(1, 6 * mm)])
    inhalt.append(Paragraph(f"{len(zeilen)} aktuell laufende Kurse", styles["Normal"]))

    dokument.build(inhalt)
    return dateiname

def print_out(zeilen):
    global sicher

    if not zeilen:
        print("Keine aktuell laufenden Kurse gefunden.")
        print("Status:     {}".format("OK" if sicher else "UNVOLLSTAENDIG"))
        return

    # Kopfbereich für die druckbare, zentral abzuhakende Evakuierungsliste
    stand = jetzt.strftime("%d.%m.%Y %H:%M:%S")

    print("=" * 80)
    print(" WEBUNTIS EVAKUIERUNGSLISTE")
    print("=" * 80)
    print(f" Datenstand: {stand}")
    print(" Status:     {}".format("OK" if sicher else "UNVOLLSTAENDIG"))
    print("=" * 80)
    print()

    header = ["Draussen", "Lehrer", "Raum", "Zeit", "Status", "Klasse(n)", "Fach"]
    druckzeilen = [
        [
            "",
            lehrer,
            raeume,
            zeit,
            "NORMAL" if findet_statt else "ENTFALL",
            klassen,
            faecher,
        ]
        for lehrer, raeume, zeit, findet_statt, klassen, faecher in zeilen
    ]
    print(tabulate(druckzeilen, headers=header, tablefmt="grid"))

    print()
    print("-" * 80)
    print(f"{len(zeilen)} aktuell laufende Kurse")
    print("=" * 80)

def main():
    zeilen = hole_aktuelle_kurse()

    print_out(zeilen)
    dateiname = pdf_out(zeilen)
    print(dateiname)
    irl_print_pywin32(dateiname)

    print("Runtime: {}".format(datetime.now() - jetzt))

if __name__ == "__main__":
    main()

# TODO: 
# Lehrer-Kürzel --> Berechtigung Stammdaten: Lehrkraft: Lesen
# Per Mail verschicken