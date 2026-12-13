"""Machine photographs bundled with MAKRON (from Wikimedia Commons), which a
provider can choose when they have no photo of their own.

Each one shows the same type of machine, not necessarily the exact model, and
its credit is shown under it. The prototype's photos marked NOT VERIFIED (no
known source or licence) are left out on purpose.
"""
from django.templatetags.static import static
from django.utils.translation import gettext_lazy as _

# key: (label, source page, photographer, licence); the file is static/img/equipment/<key>.jpg
STOCK = {
    "cnc-milling-machine": (_("CNC milling machine (vertical machining centre)"), "https://commons.wikimedia.org/wiki/File:Fabriko_de_Sichuan_Jinxing_Compressor_Manufacturing_Co.,_Ltd_03.jpg",
        "RG72", "CC BY-SA 4.0"),
    "cnc-turning-lathe": (_("CNC turning lathe"), "https://commons.wikimedia.org/wiki/File:Small_CNC_Turning_Center.jpg",
        "Nathaniel C. Sheetz (Spangineer)", "CC BY-SA 3.0"),
    "hydraulic-press-brake": (_("Hydraulic press brake"), "https://commons.wikimedia.org/wiki/File:High-tonnage_press_brake.jpg",
        "GaspariniIndustries", "CC BY-SA 4.0"),
    "surface-grinder": (_("Surface grinding machine"), "https://commons.wikimedia.org/wiki/File:SurfaceGrinder-Proth-insetMagChuck.jpg",
        "Glenn McKechnie", "CC BY-SA 2.5"),
    "injection-moulding-machine": (_("Injection moulding machine"), "https://commons.wikimedia.org/wiki/File:Arburg-swiss_plastic_2026.jpg",
        "Bricetofly", "CC0"),
    "fabric-cutting-machine": (_("Fabric cutting machine"), "https://commons.wikimedia.org/wiki/File:BML_Bamailong_factory_workers_1-007.jpg",
        "YeraC", "CC BY-SA 4.0"),
    "laser-cutting-machine": (_("Laser cutting machine"), "https://commons.wikimedia.org/wiki/File:CNC_Laser_Cutting_Machine.jpg",
        "S zillayali", "CC BY 3.0"),
    "flow-wrap-packaging-line": (_("Flow-wrap packaging line"), "https://commons.wikimedia.org/wiki/File:Milk_bag_packaging_machine.jpg",
        "USAID Pakistan", "Public domain"),
    "powder-coating-line": (_("Powder coating booth"), "https://commons.wikimedia.org/wiki/File:Powder-Coat-Gun.jpg",
        "Alexandros T", "CC BY-SA 4.0"),
    "cnc-press-brake": (_("CNC press brake"), "https://commons.wikimedia.org/wiki/File:Automatic_tool_changer_for_press_brake.jpg",
        "GaspariniMB", "CC BY-SA 4.0"),
    "rotary-tablet-press": (_("Rotary tablet press"), "https://commons.wikimedia.org/wiki/File:Пластхим_-_цех_за_таблетиране_и_химочистка._Преса_Fette_perfecta_02.jpg",
        "Hristo Boevski", "CC BY-SA 4.0"),
    "pouch-packaging-machine": (_("Pouch packaging machine"), "https://commons.wikimedia.org/wiki/File:XtraVac_Multihead_weigher_inclined_vffs_vertical_form_fill_seal_packaging_machine_with_a_simple_conveyor_and_rotary_catching_table_-_Taken_at_Pack_Expo_Chicago_2014.jpg",
        "Jwallingford1", "CC BY-SA 3.0 / GFDL"),
    "extrusion-blow-molding-machine": (_("Extrusion blow moulding machine"), "https://commons.wikimedia.org/wiki/File:Gebäude_MT,_LCR300,_Technische_Universität,_2026_Újbuda.jpg",
        "Globetrotter19", "CC BY-SA 4.0"),
    "self-loading-concrete-mixer": (_("Self-loading concrete mixer"), "https://commons.wikimedia.org/wiki/File:Self_loading_concrete_mixer.jpg",
        "Tom sun 112", "CC BY-SA 4.0"),
    "vibratory-road-roller": (_("Vibratory road roller"), "https://commons.wikimedia.org/wiki/File:Caterpillar_CS_663E_Vibratory_soil_compactor._Spielvogel_2.jpg",
        "Spielvogel", "CC0"),
    "optical-grain-sorter": (_("Optical grain sorter"), "https://commons.wikimedia.org/wiki/File:MARK_Trendz_T20_Colour_Sorting_Machine.jpg",
        "RustyPhoton", "CC BY-SA 4.0"),
    "paper-slitter-rewinder": (_("Paper slitter rewinder"), "https://commons.wikimedia.org/wiki/File:Dual_Shaft_Slitting_machine.jpg",
        "Acheolg", "CC BY-SA 4.0"),
    "paper-guillotine": (_("Paper guillotine"), "https://commons.wikimedia.org/wiki/File:Herold_Hydraulic_Guillotine_-_Paper_Cutters,_pic_one_of_two.jpg",
        "David Adam Kess", "CC BY-SA 4.0"),
    "injection-molding-machine-250t": (_("Injection moulding machine (250 T)"), "https://commons.wikimedia.org/wiki/File:Bi_material_molding_machine.jpg",
        "Cjp24", "CC BY-SA 3.0 / GFDL"),
    "rod-rolling-mill-line": (_("Rolling mill"), "https://commons.wikimedia.org/wiki/File:ECSC_Financial_report_1994_Arvedi_Cremona_ISP_thin_slab_casting_and_rolling_1.jpg",
        "European Coal and Steel Community (© European Union)", "CC BY-SA 4.0"),
    "blister-packaging-machine": (_("Blister packaging machine"), "https://commons.wikimedia.org/wiki/File:Ayursun_Blister_machine_division_Opperating_female.jpg",
        "Aditiaudi", "CC BY-SA 4.0"),
    "offset-printing-press": (_("Offset printing press"), "https://commons.wikimedia.org/wiki/File:Offset_press_4_color.jpg",
        "Romain Salomon", "CC BY-SA 4.0"),
}

STOCK_CHOICES = [(key, value[0]) for key, value in STOCK.items()]


def stock_url(key):
    return static(f"img/equipment/{key}.jpg") if key in STOCK else ""


def stock_credit(key):
    """(photographer, licence, source page) of a bundled photo, or None."""
    if key not in STOCK:
        return None
    _label, page, author, licence = STOCK[key]
    return {"author": author, "licence": licence, "page": page}
