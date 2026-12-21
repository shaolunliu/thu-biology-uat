# 一次性腳本

放在 UAT fork（shaolunliu/thu-biology-uat），用 `.github/workflows/uat-script.yml` 手動觸發，只讀不寫。腳本可以 `import update_publications` 重用它的函式；需要外部網路（OpenAlex、ORCID）的工作都在這裡跑。
