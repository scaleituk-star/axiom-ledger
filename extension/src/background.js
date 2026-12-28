// Thin coordinator only. Extraction happens on user click, in the panel.
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});
