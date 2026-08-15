"""
Configuración central: parámetros del pipeline y paleta visual.

Toda la estética del reporte (colores, tipografía, superficies) vive aquí,
en un solo lugar, siguiendo una paleta validada para accesibilidad
(contraste y distinción bajo daltonismo, CVD deltaE >= 8 en pares
adyacentes). Cambiar la marca del reporte implica editar solo esta clase.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Palette:
    """Paleta de colores validada (accesible en claro y oscuro)."""

    # --- Superficies y tinta -------------------------------------------------
    surface_light: str = "#fcfcfb"
    surface_dark: str = "#1a1a19"
    page_light: str = "#f9f9f7"
    page_dark: str = "#0d0d0d"
    ink_primary_light: str = "#0b0b0b"
    ink_primary_dark: str = "#ffffff"
    ink_secondary_light: str = "#52514e"
    ink_secondary_dark: str = "#c3c2b7"
    ink_muted: str = "#898781"
    gridline_light: str = "#e1e0d9"
    gridline_dark: str = "#2c2c2a"
    baseline_light: str = "#c3c2b7"
    baseline_dark: str = "#383835"

    # --- Categórica (orden fijo, nunca ciclar) -------------------------------
    categorical_light: tuple = (
        "#2a78d6",  # 1 azul
        "#eb6834",  # 2 naranja
        "#1baf7a",  # 3 aqua
        "#eda100",  # 4 amarillo
        "#e87ba4",  # 5 magenta
        "#008300",  # 6 verde
        "#4a3aa7",  # 7 violeta
        "#e34948",  # 8 rojo
    )
    categorical_dark: tuple = (
        "#3987e5",
        "#d95926",
        "#199e70",
        "#c98500",
        "#d55181",
        "#008300",
        "#9085e9",
        "#e66767",
    )

    # --- Secuencial (una tonalidad, claro -> oscuro; magnitud) --------------
    sequential_blue: tuple = (
        "#cde2fb", "#b7d3f6", "#9ec5f4", "#86b6ef",
        "#6da7ec", "#5598e7", "#3987e5", "#2a78d6",
        "#256abf", "#1c5cab", "#184f95", "#104281", "#0d366b",
    )

    # --- Divergente (polaridad; correlaciones -1..1) -------------------------
    diverging_neutral_light: str = "#f0efec"
    diverging_neutral_dark: str = "#383835"

    # --- Estado (fijo, nunca usado para series) ------------------------------
    status_good: str = "#0ca30c"
    status_warning: str = "#fab219"
    status_serious: str = "#ec835a"
    status_critical: str = "#d03b3b"

    def diverging_colorscale(self, dark: bool = True) -> list:
        """Colorscale divergente azul <-> gris neutro <-> rojo para heatmaps."""
        if dark:
            lo, mid, hi = self.categorical_dark[0], self.diverging_neutral_dark, self.categorical_dark[7]
        else:
            lo, mid, hi = self.categorical_light[0], self.diverging_neutral_light, self.categorical_light[7]
        return [[0.0, lo], [0.5, mid], [1.0, hi]]

    def sequential_colorscale(self) -> list:
        n = len(self.sequential_blue)
        return [[i / (n - 1), c] for i, c in enumerate(self.sequential_blue)]


@dataclass
class EDAConfig:
    """Parámetros que gobiernan el análisis (ajustables por el usuario)."""

    # Umbrales de calidad de datos
    high_cardinality_threshold: int = 50          # únicos > esto => texto/ID, no categórico
    missing_warning_pct: float = 5.0               # % nulos -> aviso
    missing_serious_pct: float = 20.0              # % nulos -> grave
    missing_critical_pct: float = 50.0              # % nulos -> crítico
    outlier_iqr_multiplier: float = 1.5             # multiplicador rango intercuartílico
    duplicate_warning_pct: float = 1.0

    # Rendimiento con datasets grandes
    max_rows_for_plotting: int = 50_000             # por encima de esto, los gráficos de puntos usan una muestra

    # Análisis multivariado
    max_columns_correlation: int = 30                # limita la matriz de correlación por legibilidad
    max_columns_scatter_matrix: int = 6             # limita el scatter matrix por rendimiento
    max_columns_parallel: int = 10                  # limita las coordenadas paralelas (un eje por variable)
    pca_variance_target: float = 0.90               # varianza acumulada objetivo para PCA
    max_categorical_levels_shown: int = 15           # niveles mostrados en barras (resto -> "Otros")

    # Reporte
    title: str = "Reporte de Análisis Exploratorio de Datos"
    subtitle: str = ""
    dataset_name: str = ""
    sample_rows_preview: int = 10

    palette: Palette = field(default_factory=Palette)
