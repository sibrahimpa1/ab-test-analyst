/* Browser copy of the sample-size and power maths in lift/stats.py for the planner.
   tests/test_parity.py runs both on the same inputs and requires the same answers. */
var LiftPlanner = (function () {
  "use strict";
  function phi(z) { return 0.5 * (1 + erf(z / Math.SQRT2)); }
  function erf(x) {   // Abramowitz-Stegun 7.1.26 is too coarse; use a high-precision series/continued fraction
    var s = x < 0 ? -1 : 1; x = Math.abs(x);
    if (x < 3) { var sum = x, term = x, n = 0; do { n++; term *= -x * x / n; sum += term / (2 * n + 1); } while (Math.abs(term / (2 * n + 1)) > 1e-17 && n < 200); return s * 2 / Math.sqrt(Math.PI) * sum; }
    var t = 0, k; for (k = 60; k >= 1; k--) t = (k / 2) / (x + t);
    return s * (1 - Math.exp(-x * x) / Math.sqrt(Math.PI) / (x + t));
  }
  function zFor(p) {
    var a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00];
    var b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01];
    var c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549671010349718e+00, 4.374664141464968e+00, 2.938163982698783e+00];
    var d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00];
    var lo = 0.02425, q, r, x;
    if (p < lo) { q = Math.sqrt(-2 * Math.log(p)); x = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1); }
    else if (p <= 1 - lo) { q = p - 0.5; r = q * q; x = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1); }
    else { q = Math.sqrt(-2 * Math.log(1 - p)); x = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1); }
    var e = phi(x) - p;
    return x - e * Math.sqrt(2 * Math.PI) * Math.exp(x * x / 2);
  }
  function sampleSize(base, mde, alpha, power) {
    var p1 = base, p2 = base * (1 + mde), za = zFor(1 - alpha / 2), zb = zFor(power), pb = (p1 + p2) / 2;
    return Math.ceil(Math.pow(za * Math.sqrt(2 * pb * (1 - pb)) + zb * Math.sqrt(p1 * (1 - p1) + p2 * (1 - p2)), 2) / Math.pow(p2 - p1, 2));
  }
  function powerAt(base, mde, n, alpha) {
    var p1 = base, p2 = base * (1 + mde), se = Math.sqrt(p1 * (1 - p1) / n + p2 * (1 - p2) / n);
    return phi(Math.abs(p2 - p1) / se - zFor(1 - alpha / 2));
  }
  return { phi: phi, zFor: zFor, sampleSize: sampleSize, powerAt: powerAt };
})();
if (typeof module !== "undefined") module.exports = LiftPlanner;
