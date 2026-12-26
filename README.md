# SWAT ET partitioning

Splits daily evapotranspiration (ET) of forest HRUs in SWAT2012 / SWAT-T output into canopy evaporation (Ecan), transpiration (T), and soil evaporation plus understory evapotranspiration (Es), following Section 2.6 of Wang et al. (2022).

> **Note:** This is a newly rewritten version of the published method, not the original program used in the paper. It has **not been tested on real SWAT simulation output** (only on synthetic data in the SWAT2012 format). Please check the results before using them.

## Usage

Python 3, standard library only.

```bash
python et_split.py path/to/TxtInOut --lulc FRSE,FRSD,FRST
```

`--lulc` lists the land-use codes to treat as forest (default: `FRSE,FRSD,FRST`).

## Inputs (read from `TxtInOut`)

| File | Used for |
|---|---|
| `file.cio` | simulation dates; `IPRINT` must be `1` (daily output) |
| `output.hru` | `PRECIPmm`, `ETmm`, `LAI` |
| `plant.dat` | `BLAI` |
| `*.hru` | `CANMX` |

`CANMX` and `BLAI` must be the values used in the run that produced `output.hru`.

## Outputs (written to the current directory, mm)

- `et_daily.csv`: daily Ecan, T and Es for each forest HRU
- `et_annual.csv`: annual totals for each forest HRU

## Method

Equation numbers refer to the paper.

| Step | Calculation | Eq. |
|---|---|---|
| Canopy capacity | `canday = CANMX * LAI / BLAI` | 3 |
| Canopy water | `cant = min(canday, P + can0)` | 10-11 |
| Canopy evaporation | `Ecan = min(cant, ET)`; `can0` for the next day `= cant - Ecan` | 12-13, 15-16 |
| Remaining ET | `ET' = ET - Ecan` | 14, 17 |
| Transpiration | `T = ET' * min(LAI / 3, 1)` | 18, 20 |
| Soil and understory | `Es = ET' - T` | 19, 21 |

## Limitations

- This is a post-processing estimate, not a partition computed inside SWAT.
- `P` is `PRECIPmm`, which includes snowfall.
- `Es` is zero whenever `LAI >= 3`.

## Citation

You are free to use and modify this code, but **you must cite the following paper**, which is the source of the method, in any work that uses the code or its results:

> Wang, K., Onodera, S., Saito, M., Shimizu, Y., & Iwata, T. (2022). Effects of forest growth in different vegetation communities on forest catchment water balance. *Science of the Total Environment*, 809, 151159. https://doi.org/10.1016/j.scitotenv.2021.151159

## License

[MIT terms with a citation requirement](LICENSE)
