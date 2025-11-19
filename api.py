# -*- coding: utf-8 -*-
"""
api.py
学食メニューCSV (cafeteria_menu.csv) を読み込み、
選択されたメニューの合計カロリーと栄養素を返す API サーバ。
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple
import csv
import re

from flask import Flask, request, jsonify
from flask_cors import CORS

# ====== 設定 ======
CSV_PATH = Path("cafeteria_menu.csv")

# CSVのヘッダ名 → プログラム内部名への対応
_COLMAP = {
    r"^name$|メニュー名|商品名": "name",
    r"エネルギー|kcal":        "energy_kcal",
    r"炭水化物|carb":          "carbs_g",
    r"脂質|fat":               "fat_g",
    r"ビタミン.?A":            "vitaminA_ugRAE",
    r"ビタミン.?B1":           "vitaminB1_mg",
    r"食塩|塩分|salt":         "salt_g",
    r"鉄":                    "iron_mg",
}

# このキーの栄養を合計する
_NUTRIENT_KEYS = [
    "energy_kcal",
    "carbs_g",
    "fat_g",
    "vitaminA_ugRAE",
    "vitaminB1_mg",
    "salt_g",
    "iron_mg",
]


def _normalize_header(h: str) -> str:
    h = (h or "").strip()
    for pat, key in _COLMAP.items():
        if re.search(pat, h, flags=re.I):
            return key
    return h


def _to_float(x: str) -> float:
    if x is None:
        return 0.0
    m = re.search(r"-?\d+(?:\.\d+)?", str(x))
    return float(m.group(0)) if m else 0.0


@dataclass
class Dish:
    name: str
    nutrients: Dict[str, float]  # energy_kcal, carbs_g, ... を全部入れる

    @property
    def energy_kcal(self) -> float:
        return self.nutrients.get("energy_kcal", 0.0)


def load_menu(csv_path: Path) -> Dict[str, Dish]:
    """CSV -> {メニュー名: Dish} の辞書にする"""
    if not csv_path.exists():
        raise FileNotFoundError(csv_path)

    dishes: Dict[str, Dish] = {}
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        header_map = {k: _normalize_header(k) for k in (reader.fieldnames or [])}

        for row in reader:
            norm = {header_map.get(k, k): row.get(k) for k in row.keys()}
            name = (norm.get("name") or "").strip()
            if not name:
                continue

            nutrients: Dict[str, float] = {}
            for key in _NUTRIENT_KEYS:
                nutrients[key] = _to_float(norm.get(key))

            dishes[name] = Dish(name=name, nutrients=nutrients)

    return dishes


# ====== Flask アプリ ======
app = Flask(__name__)
CORS(app)

DISHES: Dict[str, Dish] = load_menu(CSV_PATH)


@app.route("/")
def index():
    return "Niigata Univ cafeteria API is running. POST /get_nutrition"


@app.route("/menu_list", methods=["GET"])
def menu_list():
    names = sorted(DISHES.keys())
    return jsonify({"menus": names})


@app.route("/get_nutrition", methods=["POST"])
def get_nutrition():
    """
    { userInfo, meals } を受け取り、
    合計カロリー + 栄養素 + 推奨量 を返す。
    """
    data = request.get_json(force=True, silent=True) or {}
    meals = data.get("meals") or {}

    selected: List[Dish] = []
    not_found: List[str] = []

    for key in ["meal1", "meal2", "meal3", "meal4", "meal5", "meal6"]:
        name = (meals.get(key) or "").strip()
        if not name or name == "none":
            continue
        dish = DISHES.get(name)
        if dish is None:
            not_found.append(name)
        else:
            selected.append(dish)

    # 何も選ばれていない場合
    if not selected:
        return jsonify({
            "total_kcal": 0.0,
            "breakdown": [],
            "not_found": not_found,
            "total": {
                "energy": 0, "carbs": 0, "fat": 0,
                "vitaminA": 0, "vitaminB1": 0,
                "salt": 0, "iron": 0
            },
            "recommended": {
                "energy": 0, "carbs": 0, "fat": 0,
                "vitaminA": 0, "vitaminB1": 0,
                "salt": 0, "iron": 0
            }
        })

    # 栄養素合計
    total_nut: Dict[str, float] = {k: 0.0 for k in _NUTRIENT_KEYS}
    for d in selected:
        for k in _NUTRIENT_KEYS:
            total_nut[k] += d.nutrients.get(k, 0.0)

    # 表示用の簡略キー
    total_for_front = {
        "energy":   total_nut["energy_kcal"],
        "carbs":    total_nut["carbs_g"],
        "fat":      total_nut["fat_g"],
        "vitaminA": total_nut["vitaminA_ugRAE"],
        "vitaminB1": total_nut["vitaminB1_mg"],
        "salt":     total_nut["salt_g"],
        "iron":     total_nut["iron_mg"],
    }

    # とりあえず固定の「1日あたり目安値」（ざっくり）
    recommended = {
        "energy":   2100.0,  # kcal
        "carbs":    300.0,   # g
        "fat":      60.0,    # g
        "vitaminA": 800.0,   # µgRAE
        "vitaminB1": 1.4,    # mg
        "salt":     7.5,     # g
        "iron":     7.0,     # mg
    }

    breakdown: List[Tuple[str, float, int]] = [
        (d.name, d.energy_kcal, 1) for d in selected
    ]

    return jsonify(
        {
            "total_kcal": round(total_for_front["energy"], 1),
            "breakdown": breakdown,
            "not_found": not_found,
            "total": total_for_front,
            "recommended": recommended,
        }
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
