AMAN TEMP MAIL API - Advanced

Termux:  pip install -r requirements.txt  &&  python app.py
Dashboard: http://127.0.0.1:8081/  (pehli baar API key khud daalo)
Test: http://127.0.0.1:8081/api?name=test&count=1&key=YOURKEY

Providers: mail.tm + mail.gw (ek limit de to doosra apne aap).
Public deploy (Vercel) se pehle env set karo: API_KEY, ADMIN_KEY.
Vercel free par request ~10 sec tak chalti hai, /wait wahan chhota chalega.
