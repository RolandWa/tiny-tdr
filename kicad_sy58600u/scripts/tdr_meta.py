"""tdr_meta.py - single source of the project identity (title block, version, date) shared by
gen_schematic.py (schematic title block), build_pcb.py (PCB title block + Top silkscreen) and
mech\\gen_sticker.py (enclosure sticker), so the three always carry the same name, revision and date.

USAGE: imported by those scripts; ``python -B tdr_meta.py`` prints the values.  Changes no state.
Change REV / DATE here and re-run the generators (user rule 2026-12-31: PCB and sticker carry project name,
version and date; PCB title block = schematic title block).
"""
PROJECT_NAME = "Tiny TDR"                          # product name shown on PCB silkscreen, sticker, title block
TITLE = "Tiny TDR - SY58600U + XIAO ESP32-C3"      # schematic / PCB title block title
SHORT_DESC = "SY58600U + XIAO ESP32-C3"            # second line on silkscreen / sticker
REV = "C"                                          # board revision: A = first draft, B = placement rev B, C = U3 Schmitt buffer + SW/LED on Top (2026-12-31)
DATE = "2026-12-31"                                # issue date (ISO 8601) of this revision
COMPANY = "tiny-tdr, branch feature/sy58600u-xiao-usb-tdr"
COMMENT1 = "Derived from TDR1 (tiny-tdr) and the XIAO ESP32-C3 sheet of wireless-esp8266-dap"
COMMENT2 = "SY58600U data: Micrel datasheet Rev.C 08/2007; buffer SN74LVC2G14DBV; layout rev C"
SILK_LINE1 = "%s  rev %s" % (PROJECT_NAME.upper(), REV)    # e.g. "TINY TDR  rev C"
SILK_LINE2 = "%s  %s" % (SHORT_DESC, DATE)

if __name__ == "__main__":
    for k in ("TITLE", "REV", "DATE", "COMPANY", "COMMENT1", "COMMENT2", "SILK_LINE1", "SILK_LINE2"):
        print(k, "=", globals()[k])
