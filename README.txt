AMAN TEMP MAIL API - Advanced (education ke liye)

API KEY (default): aman643400
  Apni key chahiye to Vercel mein Environment Variable:  API_KEY = apni-key  (phir Redeploy)
  Env set hoga to wahi chalegi, default band ho jayegi. Admin ke liye ADMIN_KEY (optional).

TERMUX:
  pip install -r requirements.txt
  python app.py            -> http://127.0.0.1:8081/
  Apni key ke saath:  API_KEY=meri-key python app.py

APP: pehli baar gear dabake API KEY daalo.
Test: /api?name=test&count=1&key=aman643400
UI: / = single-mail app,  /multi = multi-email dashboard.
Providers: mail.tm + mail.gw (ek limit de to doosra apne aap).
Vercel free par request ~10 sec tak chalti hai, /wait wahan chhota chalega.
