"""Display capitalised wire headlines without losing acronyms and equipment IDs."""
import re

ACRONYMS = set("""
IAF HADR DRDO ISRO HAL ADA BEL BDL BEML BHEL GSL MDL GRSE CSL INS ICG ICGS INAS
INHS ASW ASW-SWC DSC AVSM VSM PVSM ADC MVC SM VVIP ATAGS LCA AMCA HTT LCH LUH
ICBM SLBM UAV UCAV USV UUV AUV HEAUV ROV UAS AI EO IR EW AESA MRO PSU DPSU IIT
DAC CAG CCS ARDE ITR DG QA GSAT PSLV GSLV SSLV RLV VSHORADS QRSAM MRSAM BMD
AEW AWACS BVR BVRAAM ATGM MBT FICV FRCV NPOL LRDE DARE HQ WAC AFA R D RFP RFI
NATO UAE UK USA US EU UN II III IV VI VII VIII IX
""".split())
NAMES = {word.upper():word for word in """
MoD BrahMos iDEX Tejas Ankur Pinaka Akash Agni Pralay Prachand Astra Rudram Shakti
Zorawar Amini Aparajit Vikrant Kalvari Arihant Nilgiri Mumbai Delhi New Visakhapatnam
Kashmir Ladakh Jammu India Indian Navy Army Air Force Coast Guard Ministry Defence
Andaman Nicobar Chennai Bengaluru Hyderabad Kanpur Kochi Tambaram Kolkata
Pune Goa Odisha Chandipur Rajasthan Gujarat Uttar Pradesh Andhra Kerala Tamil Nadu
Arunachal Uttarakhand Manipur Nagaland Assam Leh Kargil Sri Lanka Japan Japanese
United States American France Russia Israel Germany Australia Royal Oman Mauritius
""".split()}
TOKEN = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*")

def display_title(title):
    if not title.isupper():
        return title
    def word(m):
        token = m.group()
        if token in ACRONYMS or any(ch.isdigit() for ch in token):
            return token
        if "-" in token:
            return "-".join(NAMES.get(x, x if x in ACRONYMS else x.lower()) for x in token.split("-"))
        return NAMES.get(token, token.lower())
    result = TOKEN.sub(word, title)
    return re.sub(r"[a-zA-Z]", lambda m:m[0].upper(), result, count=1)
