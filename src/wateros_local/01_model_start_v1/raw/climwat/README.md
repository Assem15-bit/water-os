# CLIMWAT 2.0 extracted station data (reference only, not a build input)

Source: official CLIMWAT 2.0 download
https://www.fao.org/fileadmin/user_upload/faowater/Applications/CLIMWAT2.zip
(announced at https://www.fao.org/land-water/resources/tools/software/climwat/en).

The zip contains only a Windows self-extractor (GkWare SFX Lib V1.92), which
7-Zip (16.02 and official 23.01) cannot open. On 2026-11-23 the compressed
payload was recovered manually: the SFX stores one zlib stream; inside it, the
station database holds fixed 481-byte records (8-char code, 3-char country,
24-char country name, 24-char station name, 6-byte header, then 8 monthly
arrays of 12 little-endian int32 values, each preceded by a 4-byte zero
separator). Array order per the CLIMWAT documentation: Tmax, Tmin, RH, wind,
sunshine, radiation, ET0 (FAO-56 Penman-Monteith), rainfall. Scaling: all
values x100 except wind (km/day x100 as read). Interpretation cross-checked
against the published Sakha CROPWAT climatology (Swelam & El-Marsafawy 2019,
Fig. 1): extracted Sakha ET0 agrees within ~10-15% for all compared months.

Coverage: mostly 1971-2000 long-term monthly means (per CLIMWAT 2.0
documentation, Munoz & Grieser 2006,
http://www.juergen-grieser.de/downloads/CLIMWAT_2.pdf).

climwat2_extracted_stations.csv: the six Egyptian stations most relevant to
Kafr El-Sheikh (SAKHA is in Kafr El-Sheikh governorate; BALTIM is its coast;
TANTA, MANSOURA, ALEXANDRIA, CAIRO for regional context). The extraction
recovered all 32 Egyptian stations; ask if more are needed.
