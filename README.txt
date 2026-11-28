AMAN TEMP MAIL API - Premium

Termux:
  pip install -r requirements.txt
  python app.py
Dashboard: http://127.0.0.1:8081/  (pehli baar API key khud daalo)
Test: http://127.0.0.1:8081/api?name=test&count=1&key=YOURKEY

Public deploy (Vercel) se pehle env set karo: API_KEY aur ADMIN_KEY (default keys mat rakho).
Vercel free par har request ~10 sec tak chalti hai, isliye /wait wahan chhota chalega.
