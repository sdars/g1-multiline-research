import Java from "frida-java-bridge";

// 只用于 Play 购买验证页：把密码写入当前可见的 TextInputEditText。
// 密码由调用方从环境变量读入，脚本和仓库中不保存密码。
function setText(v, pw) {
  try {
    if (!v.isEnabled()) return false;
    v.requestFocus();
    v.setText(pw);
    return true;
  } catch (e) {
    return false;
  }
}

rpc.exports = {
  setpw: function (pw) {
    var hits = 0;
    Java.perform(function () {
      [
        "com.google.android.material.textfield.TextInputEditText",
        "android.widget.EditText"
      ].forEach(function (className) {
        try {
          Java.choose(className, {
            onMatch: function (view) { if (setText(view, pw)) hits++; },
            onComplete: function () {}
          });
        } catch (e) {
          send({ ev: "setpw_error", className: className, message: String(e) });
        }
      });
      send({ ev: "setpw_done", hits: hits });
    });
    return "ok";
  }
};
