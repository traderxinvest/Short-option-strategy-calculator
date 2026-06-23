from flask import Flask, render_template, request, jsonify
from datetime import datetime, date

app = Flask(__name__)

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/calc_put", methods=["POST"])
def calc_put():
    data = request.get_json()

    try:
        spot = float(data["spot"])
        assert spot > 0
    except:
        return jsonify({"error": "⚠️ 標的現價格式錯誤"})

    try:
        strike = float(data["strike"])
        assert strike > 0
    except:
        return jsonify({"error": "⚠️ 行權價格式錯誤"})

    if strike >= spot:
        return jsonify({"error": f"⚠️ 行權價（${strike:.2f}）須低於標的現價（${spot:.2f}），Short Put 應為價外（OTM）"})

    try:
        premium = float(data["premium"])
        assert 0 < premium < strike
    except:
        return jsonify({"error": "⚠️ 期權金格式錯誤，須大於 0 且小於行權價"})

    exp_date = _parse_date(data.get("expiry", ""))
    if not exp_date:
        return jsonify({"error": "⚠️ 日期格式錯誤，請輸入如：2025-08-15"})

    days = (exp_date - date.today()).days
    if days <= 0:
        return jsonify({"error": "⚠️ 到期日必須晚於今天！"})

    try:
        margin = float(data["margin"])
        assert margin > 0
    except:
        return jsonify({"error": "⚠️ 保證金格式錯誤"})

    try:
        thresh_cost   = float(data["thresh_cost"])   / 100
        thresh_margin = float(data["thresh_margin"]) / 100
        assert 0 < thresh_cost < 10 and 0 < thresh_margin < 10
    except:
        return jsonify({"error": "⚠️ 門檻格式錯誤"})

    net_cost      = strike - premium
    premium_total = premium * 100
    otm_pct       = (spot - strike) / spot * 100
    cost_annual   = (premium / net_cost)       * (365 / days)
    margin_annual = (premium_total / margin)   * (365 / days)
    ratio_c           = thresh_cost * days / 365
    min_prem_cost     = (strike * ratio_c) / (1 + ratio_c)
    min_prem_margin   = thresh_margin * margin * days / 365 / 100
    cost_pass         = cost_annual   >= thresh_cost
    margin_pass       = margin_annual >= thresh_margin

    if cost_pass and margin_pass:
        verdict, verdict_color = "✅ 兩項均達標，值得操作！", "green"
    elif not cost_pass and not margin_pass:
        verdict, verdict_color = "❌ 兩項均未達標，不建議操作", "red"
    else:
        failed = "接貨成本回報" if not cost_pass else "保證金回報"
        verdict, verdict_color = f"⚠️ {failed}未達標，需要再評估", "orange"

    return jsonify({
        "spot":              f"${spot:.2f}",
        "otm_pct":           f"{otm_pct:.2f}% 價外",
        "otm_color":         "green" if otm_pct >= 5 else "orange" if otm_pct >= 2 else "red",
        "days":              f"{days} 天",
        "net_cost":          f"${net_cost:.2f} / 股",
        "total_cost":        f"${strike * 100:,.2f}",
        "premium_total":     f"${premium_total:,.2f}",
        "breakeven":         f"${net_cost:.2f}",
        "margin_show":       f"${margin:,.2f}",
        "min_prem_cost":     f"${min_prem_cost:.2f} / 股",
        "min_prem_margin":   f"${min_prem_margin:.2f} / 股",
        "cost_annual_pct":   round(cost_annual * 100, 2),
        "margin_annual_pct": round(margin_annual * 100, 2),
        "thresh_cost_pct":   round(thresh_cost * 100, 0),
        "thresh_margin_pct": round(thresh_margin * 100, 0),
        "cost_pass":         cost_pass,
        "margin_pass":       margin_pass,
        "verdict":           verdict,
        "verdict_color":     verdict_color,
    })


@app.route("/calc_call", methods=["POST"])
def calc_call():
    data = request.get_json()

    try:
        spot = float(data["spot"])
        assert spot > 0
    except:
        return jsonify({"error": "⚠️ 標的現價格式錯誤"})

    try:
        strike = float(data["strike"])
        assert strike > 0
    except:
        return jsonify({"error": "⚠️ 行權價格式錯誤"})

    if strike <= spot:
        return jsonify({"error": f"⚠️ 行權價（${strike:.2f}）須高於標的現價（${spot:.2f}），Covered Call 應為價外（OTM）"})

    try:
        premium = float(data["premium"])
        assert premium > 0
    except:
        return jsonify({"error": "⚠️ 期權金格式錯誤，須大於 0"})

    exp_date = _parse_date(data.get("expiry", ""))
    if not exp_date:
        return jsonify({"error": "⚠️ 日期格式錯誤，請輸入如：2025-08-15"})

    days = (exp_date - date.today()).days
    if days <= 0:
        return jsonify({"error": "⚠️ 到期日必須晚於今天！"})

    try:
        shares = int(data["shares"])
        assert shares > 0
    except:
        return jsonify({"error": "⚠️ 持股數量格式錯誤"})

    try:
        cost_basis = float(data["cost_basis"])
        assert cost_basis > 0
    except:
        return jsonify({"error": "⚠️ 持倉成本格式錯誤"})

    try:
        thresh_prem = float(data["thresh_prem"]) / 100
        assert 0 < thresh_prem < 10
    except:
        return jsonify({"error": "⚠️ 期權金年化門檻格式錯誤"})

    contracts         = shares // 100
    premium_total     = premium * 100 * contracts
    pnl_per_share     = strike - cost_basis + premium
    pnl_total         = pnl_per_share * 100 * contracts
    prem_annual       = (premium / cost_basis) * (365 / days)
    otm_pct           = (strike - spot) / spot * 100
    cond1             = strike > cost_basis
    cond2             = pnl_per_share > 0
    cond3             = prem_annual >= thresh_prem
    min_prem_for_days = cost_basis * thresh_prem * days / 365

    if not cond1:
        verdict, verdict_color = f"❌ 行權價低於成本價，被行權將虧損", "red"
    elif not cond2:
        verdict, verdict_color = "❌ 被行權損益為負，不建議操作", "red"
    elif not cond3:
        verdict, verdict_color = f"⚠️ 期權金年化（{prem_annual*100:.1f}%）未達門檻", "orange"
    else:
        verdict, verdict_color = "✅ 三項條件均達標，值得操作！", "green"

    suggestions = []
    for d in [7, 14, 21, 30, 45, 60]:
        min_p = cost_basis * thresh_prem * d / 365
        suggestions.append({
            "days":      d,
            "min_prem":  round(min_p, 2),
            "min_total": round(min_p * 100, 2),
        })

    return jsonify({
        "spot":               f"${spot:.2f}",
        "strike":             f"${strike:.2f}",
        "otm_pct":            f"{otm_pct:.2f}% 價外",
        "otm_color":          "green" if otm_pct >= 5 else "orange" if otm_pct >= 2 else "red",
        "days":               f"{days} 天",
        "contracts":          f"{contracts} 張",
        "premium_total":      f"${premium_total:,.2f}",
        "cost_basis_show":    f"${cost_basis:.2f} / 股",
        "pnl_per_share":      f"${pnl_per_share:.2f} / 股",
        "pnl_total":          f"${pnl_total:,.2f}",
        "pnl_color":          "green" if pnl_total >= 0 else "red",
        "prem_annual_pct":    round(prem_annual * 100, 2),
        "thresh_prem_pct":    round(thresh_prem * 100, 0),
        "min_prem_for_days":  f"${min_prem_for_days:.2f} / 股",
        "cond1":              cond1,
        "cond2":              cond2,
        "cond3":              cond3,
        "all_pass":           cond1 and cond2 and cond3,
        "verdict":            verdict,
        "verdict_color":      verdict_color,
        "suggestions":        suggestions,
        "cost_basis_raw":     cost_basis,
        "thresh_prem_pct_raw": round(thresh_prem * 100, 1),
    })


def _parse_date(s):
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except:
            continue
    return None


if __name__ == "__main__":
    app.run(debug=True, port=5000)