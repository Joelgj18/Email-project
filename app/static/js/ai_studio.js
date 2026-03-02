function copyHTML() {
  const htmlCode = document.getElementById("htmlCode").innerText;
  navigator.clipboard.writeText(htmlCode);
  alert("✅ HTML copied to clipboard!");
}
