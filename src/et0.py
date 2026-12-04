"""FAO-56 Penman-Monteith reference evapotranspiration (ET0), daily step.

Implements Allen et al. (1998), FAO Irrigation and Drainage Paper 56.
Validated against FAO-56 Example 18 (Uccle/Brussels, 6 July) in test_et0().

Approximation mode for the WATER OS dataset (NASA POWER daily means only):
  - Tmax = Tmin = Tmean          -> es = e0(Tmean)  (documented low bias, ~3%)
  - ea  = es * RHmean / 100      (FAO-56 eq. 48 approximation)
  - G = 0                        (daily step)
  - u2 = WS2M as provided        (POWER AG community wind is already at 2 m)
  - elevation z assumed 10 m     (Kafr El-Sheikh, sources report 8-14 m)
"""
import numpy as np

SIGMA = 4.903e-9          # Stefan-Boltzmann, MJ K-4 m-2 day-1
G_SC = 0.0820             # solar constant, MJ m-2 min-1
ALBEDO = 0.23             # grass reference albedo


def e0(t):
    """Saturation vapour pressure at temperature t (deg C), kPa. FAO-56 eq. 11."""
    return 0.6108 * np.exp(17.27 * t / (t + 237.3))


def vapor_slope(t):
    """Slope of saturation vapour pressure curve at t, kPa/deg C. FAO-56 eq. 13."""
    return 4098.0 * e0(t) / (t + 237.3) ** 2


def psychrometric_constant(z_m):
    """Psychrometric constant gamma, kPa/deg C. FAO-56 eq. 7/8."""
    p = 101.3 * ((293.0 - 0.0065 * z_m) / 293.0) ** 5.26   # atmospheric pressure, kPa
    return 0.000665 * p


def extraterrestrial_radiation(lat_deg, doy):
    """Extraterrestrial radiation Ra, MJ/m2/day. FAO-56 eq. 21-25."""
    phi = np.radians(lat_deg)
    j = np.asarray(doy, dtype=float)
    dr = 1.0 + 0.033 * np.cos(2.0 * np.pi * j / 365.0)
    delta = 0.409 * np.sin(2.0 * np.pi * j / 365.0 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(delta), -1.0, 1.0))
    ra = (24.0 * 60.0 / np.pi) * G_SC * dr * (
        ws * np.sin(phi) * np.sin(delta)
        + np.cos(phi) * np.cos(delta) * np.sin(ws)
    )
    return ra, 24.0 / np.pi * ws   # Ra, daylight hours N


def wind_at_2m(uz, z_wind_m):
    """Wind speed conversion to 2 m. FAO-56 eq. 47."""
    return uz * 4.87 / np.log(67.8 * z_wind_m - 5.42)


def et0_penman_monteith(tmean, rs, u2, ea, es, lat_deg, doy, z_m,
                        tmax=None, tmin=None):
    """Daily ET0, mm/day. FAO-56 eq. 6 with radiation from eq. 35-39.

    tmax/tmin optional; if omitted, tmean is used for both in the net
    longwave term (documented approximation for mean-only datasets).
    """
    if tmax is None:
        tmax = tmean
    if tmin is None:
        tmin = tmean
    tmax_k = tmax + 273.16
    tmin_k = tmin + 273.16

    ra, _n = extraterrestrial_radiation(lat_deg, doy)
    rso = (0.75 + 2e-5 * z_m) * ra                       # clear-sky, eq. 37
    rns = (1.0 - ALBEDO) * rs                            # net shortwave, eq. 38
    rs_rso = np.clip(rs / np.where(rso > 0, rso, np.nan), 0.0, 1.0)
    rnl = (SIGMA * (tmax_k ** 4 + tmin_k ** 4) / 2.0
           * (0.34 - 0.14 * np.sqrt(ea))
           * (1.35 * rs_rso - 0.35))                     # net longwave, eq. 39
    rn = rns - rnl
    g = 0.0                                              # daily step

    delta = vapor_slope(tmean)
    gamma = psychrometric_constant(z_m)

    num = 0.408 * delta * (rn - g) + gamma * (900.0 / (tmean + 273.0)) * u2 * (es - ea)
    den = delta + gamma * (1.0 + 0.34 * u2)
    return num / den, rn, ra


def et0_from_daily_means(tmean_c, rhmean_pct, wind_2m_ms, rs_mjm2,
                         lat_deg, doy, z_m=10.0):
    """ET0 for the WATER OS dataset: daily MEAN inputs only (approximation mode).

    Returns (ET0 mm/day, Rn MJ/m2/day, Ra MJ/m2/day).
    """
    tmean_c = np.asarray(tmean_c, dtype=float)
    es = e0(tmean_c)                                     # approximation: es ~ e0(Tmean)
    ea = es * np.asarray(rhmean_pct, dtype=float) / 100.0
    et0, rn, ra = et0_penman_monteith(
        tmean_c, np.asarray(rs_mjm2, dtype=float),
        np.asarray(wind_2m_ms, dtype=float), ea, es,
        lat_deg, doy, z_m, tmax=None, tmin=None)
    return et0, rn, ra


def et0_from_daily_full(tmax_c, tmin_c, rhmean_pct, wind_2m_ms, rs_mjm2,
                        lat_deg, doy, z_m):
    """ET0 with REAL daily Tmax/Tmin (preferred FAO-56 form).

    Tmean = (Tmax+Tmin)/2 per FAO-56; es = mean of e0(Tmax), e0(Tmin);
    ea = es * RHmean/100 (FAO-56 Eq. 19 - accepted when RHmax/RHmin absent,
    noted in FAO-56 as less desirable than Eq. 17/18).
    Returns (ET0 mm/day, Rn, Ra).
    """
    tmax_c = np.asarray(tmax_c, dtype=float)
    tmin_c = np.asarray(tmin_c, dtype=float)
    tmean = (tmax_c + tmin_c) / 2.0
    es = (e0(tmax_c) + e0(tmin_c)) / 2.0
    ea = es * np.asarray(rhmean_pct, dtype=float) / 100.0
    et0, rn, ra = et0_penman_monteith(
        tmean, np.asarray(rs_mjm2, dtype=float),
        np.asarray(wind_2m_ms, dtype=float), ea, es,
        lat_deg, doy, z_m, tmax=tmax_c, tmin=tmin_c)
    return et0, rn, ra


def test_et0():
    """Validate against FAO-56 Example 18 (Uccle, Brussels, 6 July, J=187).

    Inputs: lat 50deg48'N, z=100 m, Tmax 21.5, Tmin 12.3, RHmax 84, RHmin 63,
    wind 10 km/h at 10 m, sunshine n = 9.25 h. Published ET0 = 3.88 mm/day.
    Source values cross-checked against fao.org/3/X0490E worked example.
    """
    lat = 50.0 + 48.0 / 60.0
    doy = 187
    z = 100.0
    tmax, tmin = 21.5, 12.3
    rhmax, rhmin = 84.0, 63.0
    tmean = (tmax + tmin) / 2.0
    u10 = 10.0 * 1000.0 / 3600.0
    u2 = wind_at_2m(u10, 10.0)
    ra, n_dl = extraterrestrial_radiation(lat, doy)
    rs = (0.25 + 0.50 * 9.25 / n_dl) * ra                # Angstroem eq. 35
    es = (e0(tmax) + e0(tmin)) / 2.0
    ea = (e0(tmin) * rhmax / 100.0 + e0(tmax) * rhmin / 100.0) / 2.0
    et0, rn, _ = et0_penman_monteith(tmean, rs, u2, ea, es, lat, doy, z,
                                     tmax=tmax, tmin=tmin)
    checks = {
        "u2 (exp 2.078)": (u2, 2.078),
        "Ra (exp 41.088)": (ra, 41.088),
        "daylight N (exp 16.10)": (n_dl, 16.10),
        "Rs (exp 22.072)": (rs, 22.072),
        "es (exp 1.997)": (es, 1.997),
        "ea (exp 1.409)": (ea, 1.409),
        "Rn (exp 13.283)": (rn, 13.283),
        "ET0 (exp 3.88)": (et0, 3.88),
    }
    ok = True
    for name, (got, exp) in checks.items():
        tol = 0.02 if exp > 10 else 0.005
        passed = abs(got - exp) <= tol
        ok &= passed
        print(f"  {'PASS' if passed else 'FAIL'}  {name}: got {got:.4f}")
    if not ok:
        raise AssertionError("FAO-56 Example 18 validation failed")
    print("FAO-56 Example 18 validation: all checks passed.")


if __name__ == "__main__":
    test_et0()
