"use strict";
// TOS platform auth channel (guide 8.9/8.10): requests go through
// /v2/proxy/<appid>/... and must carry BOTH the Cookie header
// (TMSESSNAME + X-Csrf-Token) and the X-Csrf-Token header.
const APP_ID = "nashealthcheck";

function getCookie(name) {
  const prefix = encodeURIComponent(name) + "=";
  return document.cookie
    .split(";")
    .map((item) => item.trim())
    .find((item) => item.startsWith(prefix))
    ?.slice(prefix.length) || "";
}

function authHeaders() {
  const sessionName = getCookie("TMSESSNAME");
  const csrfToken = getCookie("X-Csrf-Token");
  void sessionName; // sent automatically via credentials: "include"
  return {
    "Content-Type": "application/json",
    "X-Csrf-Token": csrfToken
  };
}

function showError(message) {
  const el = document.getElementById("error");
  el.textContent = message;
  el.hidden = !message;
}

async function callApi(apiName, options) {
  const response = await fetch(`/v2/proxy/${APP_ID}/${apiName}`, {
    credentials: "include",
    headers: authHeaders(),
    ...options
  });
  if (response.status === 401) {
    showError("登录已过期，请刷新 TOS 页面重新登录后再试。");
    throw new Error("unauthorized");
  }
  if (response.status === 403) {
    showError("当前账号没有使用本应用的权限，请联系管理员授权。");
    throw new Error("forbidden");
  }
  const text = await response.text();
  if (!response.ok) {
    let message = text;
    try { message = JSON.parse(text).error || text; } catch (e) { /* keep text */ }
    showError(message);
    throw new Error(message);
  }
  return text;
}

document.getElementById("scan").addEventListener("click", async () => {
  showError("");
  const button = document.getElementById("scan");
  button.disabled = true;
  try {
    const html = await callApi("scan", {
      method: "POST",
      body: JSON.stringify({
        roots: document.getElementById("roots").value,
        privacy: document.getElementById("privacy").checked
      })
    });
    document.getElementById("report").innerHTML = html;
  } catch (e) { /* error already shown */ }
  button.disabled = false;
});

document.getElementById("last").addEventListener("click", async () => {
  showError("");
  try {
    const html = await callApi("report", { method: "GET" });
    document.getElementById("report").innerHTML = html;
  } catch (e) { /* error already shown */ }
});

document.getElementById("privacy-policy").addEventListener("click", async () => {
  showError("");
  try {
    const html = await callApi("privacy", { method: "GET" });
    document.getElementById("report").innerHTML = html;
  } catch (e) { /* error already shown */ }
});

document.getElementById("clear").addEventListener("click", async () => {
  if (!window.confirm("确定清除本应用保存的报告与状态数据吗？共享文件夹文件不受影响。")) return;
  showError("");
  try {
    await callApi("clear-data", { method: "POST", body: "{}" });
    document.getElementById("report").innerHTML = "<p>本应用数据已清除。</p>";
  } catch (e) { /* error already shown */ }
});
