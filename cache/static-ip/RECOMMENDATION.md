# عنوان IP ثابت للبوت: التوصية وخطوات التنفيذ

تاريخ البحث: 2026-10-16. بحث للقراءة فقط: لم يتم شراء أي شيء ولا فتح أي حساب ولا لمس الراوتر.

## الخلاصة

1. **أنصحك بـ Oracle Cloud في منطقة جدة** (`Saudi Arabia West (Jeddah)`، الرمز `me-jeddah-1`). تأخذ سيرفرًا صغيرًا من الفئة المجانية الدائمة (Ampere A1: نواة واحدة و6 جيجا ذاكرة، Ubuntu 24.04)، وتحجز له **عنوان IPv4 ثابتًا**. **التكلفة: 0 دولار في الشهر** ما دمت ضمن الحدود المجانية، وتشمل 10 تيرابايت من البيانات الخارجة كل شهر.
2. **لماذا هذا الخيار:** العنوان سعودي، فيطابق بلد إقامتك المسجّل في التحقق عند Binance وBybit وOKX، ولا تقيّد أيٌّ منها السعودية. قِسنا الاتصال من جهازك إلى جدة فكان حوالي 30 ملّي ثانية فقط.
3. **شرط مهم:** بعد فتح الحساب، رقِّه إلى **Pay As You Go**، ويبقى مجانيًا ما دمت ضمن الحدود. السبب أن أوراكل قد توقف السيرفرات المجانية "الخاملة"، والسيرفر الذي يمرّر النفق فقط يبدو خاملًا بطبيعته. أضف أيضًا تنبيه ميزانية عند 1 دولار.
4. **البديل:** إذا رُفض تسجيلك في أوراكل أو لم تتوفر سعة، استخدم **Alibaba Cloud في الرياض** (`me-central-1`): سيرفر صغير مع عنوان ثابت. السعر يظهر في لوحة التحكم عند الطلب؛ تقديري من بضعة دولارات إلى حوالي 15 دولارًا في الشهر، ولم أتحقق منه. يمكن لاحقًا تشغيله نفقًا احتياطيًا ثانيًا.
5. **خيارات استبعدتها:**
   - **Google في الدمام:** من عنوان فوترته سعودي يجب أن يشتري عن طريق الموزّع CNTXT بفواتير رسمية، وهذا عمليًا غير متاح للأفراد.
   - **AWS في البحرين والإمارات:** ضربتها مسيّرات في مارس وأبريل 2026، ولم تُستعد حتى منتصف سبتمبر.
   - **Azure في السعودية:** موعدها الربع الرابع من 2026، ولم يتأكد تشغيلها.
   - **طوكيو وسنغافورة وهونغ كونغ ودبي:** واحدة على الأقل من المنصات الثلاث تمنع هذه البلدان.
6. **الفكرة:** الراوتر يرسل **حركة الحاوية 172.31.0.2 فقط** داخل نفق WireGuard إلى السيرفر، والسيرفر يمرّرها إلى الإنترنت بعنوانه الثابت. لا توجد مفاتيح على السيرفر، وكل ما يمرّ فيه مشفّر بـ TLS.
7. **إذا سقط النفق:** يرجع الراوتر تلقائيًا إلى خطّك المباشر خلال حوالي 30 ثانية.
   - بيانات السوق والإيميل تستمر.
   - الطلبات الموقّعة ترفضها المنصات لأن العنوان غير مسموح.
   - البوت يوقف الصفقات الجديدة ويرسل لك إيميلًا.
   - الصفقات المفتوحة يحميها وقف الخسارة المسجّل على المنصة نفسها.
8. **ما تحتاجه أنت:** بطاقة ائتمانية Visa أو Mastercard مفعّلة للشراء الدولي (لا تُقبل البطاقة مسبقة الدفع ولا الافتراضية)، ورقم جوال، وأن تقبل شروط أوراكل بنفسك.
9. **التنفيذ:** كل الخطوات في الأسفل، بأوامر جاهزة للنسخ. **قبل أي أمر راوتر تحقّق منه بـ `/console/inspect`.**

---

## 1) ماذا سنبني

```
الحاوية 172.31.0.2 ──(الراوتر يختار)──► نفق WireGuard "wg-exit" ──► سيرفر أوراكل في جدة (عنوان ثابت) ──► Binance / Bybit / OKX
                         │
                         └─ إذا سقط النفق: الخط المباشر pppoe-out1 (العنوان المتغير)
اللابتوب والجوال وباقي البيت: يبقون على الخط المباشر كما هم الآن (لا يتغير شيء)
```

- عنوانا النفق: السيرفر `10.88.0.1` والراوتر `10.88.0.2` (الشبكة `10.88.0.0/30`). اخترتهما حتى لا يتعارضا مع نفق الجوال `10.77.0.0/24`.
- منفذ السيرفر: UDP `51820`. منفذ الراوتر لهذا النفق: `13232`، وهو مختلف عن منفذ نفق الجوال.
- السيرفر لا يحمل أي مفتاح منصة. هو يمرّر حزمًا مشفّرة فقط، والاتصال بالمنصات مشفّر من الحاوية إلى المنصة مباشرة.

## 2) مقارنة الخيارات

| الخيار | السعر الشهري (أصغر سيرفر + IPv4 + البيانات) | التسجيل | WireGuard | السمعة والملاحظات | المنصات من هذا البلد |
|---|---|---|---|---|---|
| **Oracle – جدة (me-jeddah-1)** ✅ | **0$**: سيرفر A1 بنواة و6 جيجا، أو E2.1.Micro (1 جيجا، سرعة 50 Mbit/s فقط). قرص 50 جيجا من أصل 200 مجانية. 10 تيرابايت خروج مجانًا. العنوان المحجوز: لم أجد له سعرًا منشورًا (تأكد في Cost Estimator) | بطاقة ائتمانية (لا مسبقة الدفع ولا افتراضية ولا بطاقة خصم بالرقم السري) + جوال + إيميل. **منطقة البيت تُختار مرة واحدة** | نعم، موجود في نواة Ubuntu 24.04 | المنطقة تعمل منذ 2020. يحذف السيرفرات المجانية الخاملة (الحل: الترقية إلى PAYG). أحيانًا تظهر رسالة "out of host capacity". تقارير عن رفض بعض التسجيلات بلا سبب | سعودي: مسموح في الثلاث |
| Oracle – الرياض (me-riyadh-1) | 0$ إذا اخترتها منطقة البيت. وإلا فهي مدفوعة: حوالي 10$ (تقديري من أسعار A1: 0.01$ لكل نواة في الساعة + 0.0015$ لكل جيجا في الساعة + القرص) | كما سبق | نعم | تعمل منذ أغسطس 2024 عند Center3 (stc) | سعودي: مسموح |
| Alibaba Cloud – الرياض (me-central-1) | يظهر في لوحة التحكم فقط. تقديري من 5 إلى 15$، ولم أتحقق منه | بطاقة + غالبًا تحقق هوية. هل يقبل الحساب الدولي هذه المنطقة؟ **لم أتحقق** | نعم (Ubuntu) | منطقة شريكة تديرها SCCC (مشروع مشترك مع stc)، فيها منطقتا توفر | سعودي: مسموح |
| Huawei Cloud – الرياض | العنوان يُحاسب بسرعة الخط (مثال الموقع الدولي: 4.86$ لكل Mbit/s شهريًا حتى 5 Mbit/s)، ولم أجد سعر الرياض | بطاقة + تحقق هوية | نعم | لم أتحقق | سعودي: مسموح |
| مزوّد VPS سعودي (مثل Wafai Cloud) | إعلان من يوليو 2025: من 70 ريالًا شهريًا (نواة، 1 جيجا، 200 جيجا بيانات، عنوان ثابت). موقعهم رفض القراءة الآلية | غير معروف | نعم إذا قدّم Ubuntu أو Debian | شركة صغيرة. الدعم والجودة غير معروفين | سعودي: مسموح |
| Google Cloud – الدمام (me-central2) | e2-micro حوالي 9.78$ (حسب قائمة أسعار مستقلة) + عنوان + بيانات | **صاحب عنوان الفوترة السعودي يجب أن يشتري عن طريق CNTXT** (لأي منطقة)، والدمام تحتاج فواتير رسمية. وردت تقارير أن تسجيل الأفراد متوقف | نعم | — | ❌ غير متاح لك عمليًا |
| Azure – شرق السعودية | مخطط له في الربع الرابع 2026، ولم يتأكد تشغيله | بطاقة + جوال | نعم | منطقة الإمارات الشمالية في دبي، وBybit تمنع دبي | ❌ ليس الآن |
| AWS – البحرين والإمارات | t4g.nano + عنوان 3.65$ + البيانات | بطاقة | نعم | **ضربتها مسيّرات في مارس وأبريل 2026، والبحرين ما زالت متوقفة (تحديث متوقع أوائل 2027)**. منطقة السعودية متوقعة في ديسمبر 2026 | ❌ |
| Vultr أو Linode – طوكيو أو سنغافورة | حوالي 5-6$ تشمل العنوان وأكثر من 1 تيرابايت (تقريبي، لم أراجعه) | بطاقة | نعم | جيد | ❌ انظر الجدول التالي |

**هل تقبل المنصات الطلبات حسب بلد العنوان؟** (المصادر في الأسفل)

| بلد العنوان | Binance | Bybit | OKX |
|---|---|---|---|
| **السعودية** | ✅ بلد إقامتك، وتتداول منه الآن | ✅ ليست في قائمة المنع الرسمية (آخر تحديث 7 مايو 2026) | ✅ ليست في قائمة الأماكن المقيّدة (آخر تحديث 8 يوليو 2026) |
| الإمارات (دبي) | الخدمة بحسب الإقامة عن طريق كيان إماراتي، والوضع غير واضح لحساب سعودي | ❌ **دبي ممنوعة** على Bybit العالمية | لها كيان محلي، وليست مقيّدة |
| البحرين | لها كيان بحريني | ليست ممنوعة | غير مذكورة |
| اليابان (طوكيو) | ❌ توقفت عن خدمة المقيمين في اليابان في 2023، والبديل Binance Japan بلا عقود | ❌ تحجب عناوين اليابان منذ 2026 (أخبار) | ❌ **اليابان مقيّدة** |
| سنغافورة | ❌ انسحبت في 2021-2022 (أخبار) | ❌ **سنغافورة ممنوعة** | مسموحة (لها كيان محلي) |
| هونغ كونغ | ❌ العقود مقيّدة منذ 2021 (أخبار) | ❌ ممنوعة | ❌ مقيّدة |

**قياس من جهازك** (زمن فتح الاتصال عبر الواي فاي، 2026-10-16): جدة حوالي 31 ms، الرياض 28-32 ms، دبي 136-160 ms، سنغافورة 197-207 ms، طوكيو 253-281 ms.

## 3) التوصية

- **الخيار الأول:** Oracle Cloud، منطقة البيت **جدة `me-jeddah-1`**. السيرفر `VM.Standard.A1.Flex` بنواة واحدة و6 جيجا ونظام Ubuntu 24.04، مع **عنوان IPv4 محجوز**. الحساب مرقّى إلى Pay As You Go. **التكلفة 0$ في الشهر**، وتنبيه الميزانية عند 1$.
  - إذا لم تظهر جدة عند التسجيل، اختر **الرياض `me-riyadh-1`**.
  - إذا ظهرت رسالة "out of host capacity" لسيرفر A1، جرّب لاحقًا أو استخدم `VM.Standard.E2.1.Micro`، وهو مجاني أيضًا. لكن سرعته 50 Mbit/s، فخفّض حدّ تنزيل الأرشيف إلى 40 Mbit/s.
- **لماذا جدة:** على الساحل الغربي، فهي أبعد مدينة عن مناطق الضربات في الخليج. فيها نقاط وصول الكابلات البحرية إلى آسيا وأوروبا. وقِسناها 31 ms.
- **البديل:** **Alibaba Cloud، الرياض `me-central-1`**: أصغر سيرفر مع Elastic IP. استخدمه إذا رفضت أوراكل الحساب. ولاحقًا يمكن أن يكون نفقًا احتياطيًا ثانيًا: تضيف عنوانه إلى مفاتيح المنصات الثلاث، ويوجّه الراوتر إليه بـ `distance=2`. **تحقّق أولًا** من أن حسابك الفردي يستطيع الشراء في هذه المنطقة ومن سعرها في لوحة التحكم.
- **الحجم المتوقع:** كل حركة الحاوية ستمرّ في النفق: الأرشيف وبيانات السوق وأدوات الذكاء الاصطناعي. قد تصل إلى مئات الجيجابايت شهريًا، وأوراكل تعطي 10 تيرابايت مجانًا، فلا مشكلة. مع مزوّد يحاسب على البيانات ستصبح تكلفة كبيرة.

## 4) الخطوات (بالترتيب)

> كل كتلة مكتوب عليها **[شغّل]** أو **[لا تشغّل]**. أوامر الراوتر مكتوبة لنسخة 7.24.5. **تحقّق منها أولًا بـ `/console/inspect`** في الخطوة R0.
> المفاتيح العامة (public key) ليست سرًّا، ويجوز نسخها في الدردشة. المفاتيح الخاصة (private key) لا تُطبع ولا تُنسخ أبدًا.

### A) فتح حساب أوراكل (أنت بنفسك، حوالي 20 دقيقة)
1. ادخل `oracle.com/cloud/free` واضغط **Start for free**.
2. البلد Saudi Arabia، ونوع الحساب **Individual**. أكّد الإيميل، واختر كلمة مرور قوية (لا تكتبها لي).
3. **Home Region:** اختر **Saudi Arabia West (Jeddah)**. هذا الاختيار نهائي ولا يتغير.
4. أدخل رقم الجوال (رمز SMS)، ثم العنوان، ثم البطاقة. ستُحجز قيمة صغيرة مؤقتًا ثم تُعاد. إذا رُفضت البطاقة، فعّل الشراء الدولي من تطبيق البنك. ولا تكرر محاولة فتح الحساب أكثر من مرة: إذا رُفض، تواصل مع دعمهم في الدردشة.
5. اقرأ الشروط واقبلها بنفسك، ثم انتظر إيميل "account ready".
6. فعّل **العامل الثاني للدخول** (MFA) إذا طُلب منك، وغالبًا هو إجباري.
7. **رقِّ الحساب:** `Billing & Cost Management` ← `Upgrade and Manage Payment` ← **Pay As You Go**. السيرفرات المجانية تبقى مجانية.
8. **تنبيه الميزانية:** `Billing & Cost Management` ← `Budgets` ← `Create Budget` بمبلغ **1 USD**، وتنبيه عند 100% يُرسل إلى إيميلك.

### B) الشبكة والعنوان الثابت والسيرفر (في لوحة أوراكل، حوالي 15 دقيقة)
1. **الشبكة:** `Networking` ← `Virtual Cloud Networks` ← `Start VCN Wizard` ← **Create VCN with Internet Connectivity**. سمّها `trader-exit-vcn` واترك الباقي كما هو.
2. **فتح منفذ النفق:** افتح `Security List` الخاصة بالشبكة العامة (Public Subnet) ← `Add Ingress Rule`:
   - Source CIDR `0.0.0.0/0`
   - IP Protocol **UDP**
   - Destination Port **51820**
   - اترك قاعدة SSH (TCP 22) الموجودة كما هي.
3. **حجز العنوان الثابت:** `Networking` ← `IP Management` ← `Reserved Public IPs` ← **Reserve Public IP Address** باسم `trader-exit-ip`. سجّل العنوان، وهو **FIXED_IP** في كل ما يلي.
4. **مفتاح دخول جديد للسيرفر** من اللابتوب (PowerShell):

   **[شغّل]** على اللابتوب. لا يطبع أي سر؛ والملف `.pub` عام. يمكنك وضع عبارة مرور، فـ ssh-agent عندك يحفظها.
   ```powershell
   ssh-keygen -t ed25519 -f "$env:USERPROFILE\.ssh\trader_exit_ed25519" -C trader-exit
   Get-Content "$env:USERPROFILE\.ssh\trader_exit_ed25519.pub"
   ```
5. **إنشاء السيرفر:** `Compute` ← `Instances` ← `Create instance`:
   - الاسم `trader-exit`.
   - Image: **Canonical Ubuntu 24.04**.
   - Shape: **Ampere VM.Standard.A1.Flex** بنواة واحدة (1 OCPU) و6 GB (يظهر بجانبه "Always Free-eligible").
   - Networking: `trader-exit-vcn` والشبكة العامة.
   - SSH keys: **Paste public key**، والصق سطر `.pub`.
   - اضغط Create.
6. **ربط العنوان الثابت بالسيرفر:** صفحة السيرفر ← `Attached VNICs` ← الـ VNIC الأساسي ← `IPv4 Addresses` ← (⋮) **Edit** ← Public IP type: **Reserved public IP** ← اختر `trader-exit-ip` ← Update. سيُحذف العنوان المؤقت، ويصبح عنوان السيرفر هو FIXED_IP.
7. **تأكد من بلد العنوان:** افتح موقعين لتحديد موقع العناوين (مثل ipinfo.io وipapi.co) واكتب FIXED_IP. يجب أن يظهر **Saudi Arabia**. إذا ظهر بلد آخر، احذف العنوان المحجوز واحجز غيره قبل أن تضيفه إلى المنصات.

### C) أوامر السيرفر (Ubuntu 24.04، وتعمل على Debian 12 أيضًا)
**[شغّل]** للدخول من اللابتوب:
```powershell
C:\Windows\System32\OpenSSH\ssh.exe -i "$env:USERPROFILE\.ssh\trader_exit_ed25519" ubuntu@FIXED_IP
```

**C1. [شغّل] على السيرفر:** تثبيت WireGuard، وإنشاء المفاتيح (المفتاح الخاص يبقى في ملف ولا يُطبع)، وتفعيل التمرير:
```bash
sudo apt-get update && sudo apt-get install -y wireguard iptables
sudo install -d -m 700 /etc/wireguard
sudo sh -c 'umask 077; [ -f /etc/wireguard/server.key ] || wg genkey > /etc/wireguard/server.key'
sudo sh -c 'wg pubkey < /etc/wireguard/server.key > /etc/wireguard/server.pub'
echo 'net.ipv4.ip_forward=1' | sudo tee /etc/sysctl.d/99-trader-exit.conf
sudo sysctl --system | grep ip_forward
echo "SERVER PUBLIC KEY (public, safe to copy):"; sudo cat /etc/wireguard/server.pub
```
انسخ **SERVER PUBLIC KEY**، فستحتاجه في خطوات الراوتر.

**C2. [شغّل] على السيرفر:** جدار حماية ونَتْ (NAT) للنفق. السيرفر يمرّر من النفق إلى الإنترنت فقط، ويمنع الوصول إلى الشبكات الخاصة وإلى خدمة بيانات أوراكل الداخلية `169.254.169.254`. صورة Ubuntu عند أوراكل فيها قواعد REJECT مسبقة، ولهذا نضع قواعدنا قبلها:
```bash
sudo tee /etc/wireguard/exit-fw.sh >/dev/null <<'EOF'
#!/bin/sh
# Firewall and NAT for the trader exit tunnel. Usage: exit-fw.sh up|down
WAN=$(ip -4 route show default | awk '{print $5; exit}')
MSS="-p tcp --tcp-flags SYN,RST SYN -j TCPMSS --clamp-mss-to-pmtu"
case "$1" in
up)
  iptables -N TRADER-EXIT 2>/dev/null || iptables -F TRADER-EXIT
  for NET in 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16 100.64.0.0/10; do
    iptables -A TRADER-EXIT -i wg0 -d "$NET" -j DROP
  done
  iptables -A TRADER-EXIT -i wg0 -o "$WAN" -j ACCEPT
  iptables -A TRADER-EXIT -i "$WAN" -o wg0 -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
  iptables -A TRADER-EXIT -i wg0 -j DROP
  iptables -A TRADER-EXIT -o wg0 -j DROP
  iptables -C FORWARD -j TRADER-EXIT 2>/dev/null || iptables -I FORWARD 1 -j TRADER-EXIT
  iptables -C INPUT -p udp --dport 51820 -j ACCEPT 2>/dev/null || iptables -I INPUT 1 -p udp --dport 51820 -j ACCEPT
  iptables -C INPUT -i wg0 -p icmp -j ACCEPT 2>/dev/null || iptables -I INPUT 1 -i wg0 -p icmp -j ACCEPT
  iptables -t nat -C POSTROUTING -s 10.88.0.0/30 -o "$WAN" -j MASQUERADE 2>/dev/null || iptables -t nat -A POSTROUTING -s 10.88.0.0/30 -o "$WAN" -j MASQUERADE
  iptables -t mangle -C FORWARD -i wg0 $MSS 2>/dev/null || iptables -t mangle -A FORWARD -i wg0 $MSS
  iptables -t mangle -C FORWARD -o wg0 $MSS 2>/dev/null || iptables -t mangle -A FORWARD -o wg0 $MSS
  ;;
down)
  iptables -D FORWARD -j TRADER-EXIT 2>/dev/null
  iptables -F TRADER-EXIT 2>/dev/null; iptables -X TRADER-EXIT 2>/dev/null
  iptables -D INPUT -p udp --dport 51820 -j ACCEPT 2>/dev/null
  iptables -D INPUT -i wg0 -p icmp -j ACCEPT 2>/dev/null
  iptables -t nat -D POSTROUTING -s 10.88.0.0/30 -o "$WAN" -j MASQUERADE 2>/dev/null
  iptables -t mangle -D FORWARD -i wg0 $MSS 2>/dev/null
  iptables -t mangle -D FORWARD -o wg0 $MSS 2>/dev/null
  ;;
esac
exit 0
EOF
sudo chmod 755 /etc/wireguard/exit-fw.sh
```

**C3. [لا تشغّل الآن]:** هذه الخطوة بعد R1 في الراوتر، لأنها تحتاج **المفتاح العام للراوتر**. ضعه بين علامتي التنصيص في السطر الأول:
```bash
ROUTER_PUB='PASTE_ROUTER_PUBLIC_KEY_HERE'
sudo tee /etc/wireguard/wg0.conf >/dev/null <<EOF
[Interface]
Address = 10.88.0.1/30
ListenPort = 51820
MTU = 1420
PostUp = wg set %i private-key /etc/wireguard/server.key
PostUp = /etc/wireguard/exit-fw.sh up
PostDown = /etc/wireguard/exit-fw.sh down

[Peer]
# home MikroTik router (it dials in; its home IP changes, so no Endpoint here)
PublicKey = $ROUTER_PUB
AllowedIPs = 10.88.0.2/32
EOF
sudo chmod 600 /etc/wireguard/wg0.conf
sudo systemctl enable --now wg-quick@wg0
sudo wg show wg0
```

**C4. تحديثات الأمان:** Ubuntu يثبّتها تلقائيًا (unattended-upgrades). عندما تظهر عبارة "System restart required"، أعد تشغيل السيرفر بنفسك في وقت هادئ بالأمر `sudo reboot`. النفق يعود وحده بعد التشغيل، والبوت يرسل لك إيميلًا بسقوطه ثم بعودته.

### D) أوامر الراوتر (RouterOS 7.24.5)
**R0. [شغّل] أولًا:** تحقّق أن كل الخيارات المستعملة موجودة في نسختك. إذا لم يظهر أحد الخيارات في النتيجة، **توقّف وأرسل لي النتيجة**:
```
/console/inspect request=child path=interface,wireguard,add
/console/inspect request=child path=interface,wireguard,peers,add
/console/inspect request=child path=routing,table,add
/console/inspect request=child path=routing,rule,add
/console/inspect request=child path=ip,route,add
/console/inspect request=child path=tool,netwatch,add
```
الخيارات المطلوبة:
- `wireguard add`: `name listen-port mtu comment`
- `peers add`: `interface name public-key endpoint-address endpoint-port allowed-address persistent-keepalive comment`
- `routing table add`: `name fib`
- `routing rule add`: `src-address dst-address action table comment`. وفي `action` يجب أن يوجد `lookup` و`lookup-only-in-table`.
- `ip route add`: `dst-address gateway routing-table check-gateway distance`

**R1. [شغّل]:** إنشاء واجهة النفق، وطباعة **المفتاح العام فقط**:
```
/interface/wireguard/add name=wg-exit listen-port=13232 mtu=1420 comment="EXIT: tunnel to fixed-IP server"
:put [/interface/wireguard/get [find name=wg-exit] public-key]
```
> تنبيه: لا تشغّل `/interface/wireguard/print` على هذه الواجهة، لأنه يعرض المفتاح الخاص. المفتاح العام المطبوع هنا ضعه في الخطوة C3 في السيرفر، ثم شغّل C3.

**R2. [شغّل]** بعد أن تضع FIXED_IP والمفتاح العام للسيرفر مكان الكلمات الإنجليزية الكبيرة:
```
/ip/address/add address=10.88.0.2/30 interface=wg-exit comment="EXIT"
/interface/wireguard/peers/add interface=wg-exit name=exit-server public-key="SERVER_PUBLIC_KEY" endpoint-address=FIXED_IP endpoint-port=51820 allowed-address=0.0.0.0/0 persistent-keepalive=25s comment="EXIT"
```
(`allowed-address=0.0.0.0/0` لازم، لأن الردود ترجع من عناوين المنصات. والراوتر لا يضيف من هذا الخيار أي مسار تلقائي.)

**R3. [شغّل]:** الحماية. نعامل النفق كأنه خط إنترنت خارجي، ونمنع أي اتصال جديد يبدأ من جهة السيرفر. شغّل `print` أولًا حتى يقبل الراوتر `place-before=0`:
```
/interface/list/member/add list=WAN interface=wg-exit comment="EXIT"
/ip/firewall/nat/add chain=srcnat out-interface=wg-exit action=masquerade comment="EXIT: hide inner addresses behind 10.88.0.2"
/ip/firewall/filter/print
/ip/firewall/filter/add chain=forward in-interface=wg-exit connection-state=new action=drop place-before=0 comment="EXIT: nothing may start from the server side"
/ip/firewall/mangle/add chain=forward out-interface=wg-exit protocol=tcp tcp-flags=syn action=change-mss new-mss=clamp-to-pmtu passthrough=yes comment="EXIT: MSS"
```

**R4. [شغّل]:** التوجيه. نرسل **الحاوية فقط** إلى النفق، مع رجوع تلقائي إلى الخط المباشر إذا سقط النفق. القواعد الثلاث الأولى تُبقي البيت ونفق الجوال وشبكة الحاوية محلية، حتى يبقى SSH من اللابتوب والجوال يعمل. **تأكد أن شبكة نفق الجوال عندك هي `10.77.0.0/24`، وإلا فعدّلها**:
```
/routing/table/add name=via-exit fib comment="EXIT"
/ip/route/add dst-address=0.0.0.0/0 gateway=10.88.0.1 routing-table=via-exit check-gateway=ping distance=1 comment="EXIT: container default via tunnel"
/routing/rule/add dst-address=192.168.0.0/18 action=lookup-only-in-table table=main comment="EXIT: home LAN stays local"
/routing/rule/add dst-address=10.77.0.0/24 action=lookup-only-in-table table=main comment="EXIT: phone tunnel stays local"
/routing/rule/add dst-address=172.31.0.0/24 action=lookup-only-in-table table=main comment="EXIT: container network stays local"
/routing/rule/add src-address=172.31.0.2/32 action=lookup table=via-exit comment="EXIT: container via tunnel, falls back to main"
```
كيف يعمل الرجوع التلقائي: الراوتر يرسل ping إلى `10.88.0.1` كل 10 ثوانٍ تقريبًا (`check-gateway=ping`). إذا لم يرد السيرفر مرتين متتاليتين، يتوقف المسار عبر النفق. عندها القاعدة `action=lookup` تبحث في الجدول الرئيسي `main`، فتخرج الحاوية من الخط المباشر. لو استعملنا `lookup-only-in-table` لما رجعت الحاوية إلى الخط المباشر أبدًا. هذا السلوك مذكور في دليل MikroTik 7.24 عن Policy Routing.

**R5. [اختياري، شغّل]:** إشارة ثانية في سجل الراوتر:
```
/tool/netwatch/add host=10.88.0.1 type=icmp interval=30s comment="EXIT watch" down-script=":log warning \"EXIT tunnel DOWN\"" up-script=":log info \"EXIT tunnel UP\""
```

> إذا كان عندك قاعدة FastTrack في الجدار، فقواعد التوجيه تبقى تعمل لأنها ليست من الجدار. إذا رأيت أن حركة الحاوية لا تدخل النفق، أرسل لي النتيجة.

### E) الفحص
**[شغّل] في الراوتر:**
```
/interface/wireguard/peers/print proplist=name,current-endpoint-address,last-handshake,rx,tx where interface=wg-exit
/ping 10.88.0.1 count=3
/ip/route/print detail where routing-table=via-exit
/routing/rule/print
```
المتوقع:
- `last-handshake` أقل من دقيقتين.
- قيم `rx` و`tx` تزيد.
- الـ ping يرد.
- المسار عليه العلامة **A** (يعني نشط).

**[شغّل] على السيرفر:** `sudo wg show wg0`، ويجب أن يظهر "latest handshake".

**[شغّل] من اللابتوب:** حتى ترى العنوان الذي تراه المنصات:
```powershell
C:\Windows\System32\OpenSSH\ssh.exe -o BatchMode=yes -i "$env:USERPROFILE\.ssh\trader_vps_ed25519" trader@172.31.0.2 "curl -s https://checkip.amazonaws.com"
(Invoke-WebRequest https://checkip.amazonaws.com -UseBasicParsing).Content
```
المتوقع:
- السطر الأول (الحاوية) = **FIXED_IP**.
- السطر الثاني (اللابتوب) = عنوان البيت المتغير. هذا يثبت أن الحاوية وحدها تمرّ في النفق.

**اختبار الرجوع التلقائي [شغّل]:** نفّذه **قبل** ربط العنوان بالمنصات:
```
/interface/wireguard/peers/disable [find name=exit-server]
```
1. انتظر 40 ثانية، ثم شغّل `/ip/route/print detail where routing-table=via-exit`. يجب أن يكون المسار غير نشط.
2. أمر الحاوية السابق يجب أن يعطي **عنوان البيت**.
3. أعِد النفق:
   ```
   /interface/wireguard/peers/enable [find name=exit-server]
   ```
4. بعد 40 ثانية يجب أن يرجع **FIXED_IP**.

الاتصالات المفتوحة تنقطع مرة واحدة عند كل تحويل، والبوت يعيد الاتصال وحده.

### F) ربط العنوان بمفاتيح المنصات (أنت بنفسك، في موقع كل منصة)
- **Binance:** API Management ← Edit restrictions ← **Restrict access to trusted IPs only** ← اكتب FIXED_IP ← Save.
- **Bybit:** API ← Edit ← اختر خيار "السماح لعناوين محددة فقط" ← FIXED_IP.
- **OKX:** API ← Edit ← خانة IP address ← FIXED_IP.
- كل منصة تقبل أكثر من عنوان للمفتاح الواحد. إذا أضفت النفق الاحتياطي لاحقًا، أضف عنوانه أيضًا.
- بعد الربط: المفتاح يعمل **من الحاوية فقط**، لأنها وحدها تخرج من النفق، ولا يعمل من اللابتوب. وتزول قواعد حذف المفاتيح عند المنصات الثلاث: Binance تحذف المفتاح غير المربوط بعنوان، وBybit تنهيه بعد 90 يومًا، وOKX تحذفه بعد 14 يومًا دون استعمال.
- لا تلصق أي مفتاح في الدردشة. المفاتيح تُدخل فقط في نموذج البوابة المحمي عندما يجهز.

## 5) كيف يعرف البوت أن النفق سقط، وماذا يحدث للصفقات المفتوحة

**الكشف** (عمل برمجي لاحق في البوت. لا تحتاج أن تفعل شيئًا الآن):
1. **مراقبة عنوان الخروج كل 60 ثانية:** البوت يسأل خدمتين مستقلتين عن عنوانه (مثل `checkip.amazonaws.com` و`api.ipify.org`) ويقارن الجواب بـ FIXED_IP المحفوظ في الإعدادات. إذا اختلف العنوان أو لم تُجب الخدمتان مرتين متتاليتين، تصبح الحالة **EGRESS_DOWN**.
2. **رسائل الرفض من المنصات** دليل فوري على المشكلة. تحقّق من الأرقام في صفحات أخطاء كل منصة:
   - Binance: `-2015` "Invalid API-key, IP, or permissions".
   - Bybit: `10010` "Unmatched IP".
   - OKX: `50110` (العنوان غير موجود في القائمة المسموحة).
   - البوت يصنّف هذه الرسائل "عنوان غير مسموح" وليس "مفتاح خاطئ".
3. **عند EGRESS_DOWN:**
   - يوقف البوت فتح أي صفقة جديدة.
   - يجرّب قراءة موقّعة كل 30 ثانية.
   - يرسل لك **إيميلًا** عبر قناة الإيميل التي اخترتها (مثال: "النفق الثابت ساقط منذ 03:12، التداول الجديد متوقف، الصفقات محمية بأوامر الوقف على المنصة").
   - عندما يعود النفق يرسل إيميلًا ثانيًا ويستأنف تلقائيًا.
   - الإيميل يصل حتى والنفق ساقط، لأن الراوتر يرجع إلى الخط المباشر.
4. سجل الراوتر (R5) إشارة ثانية تفيد في معرفة السبب.

**الصفقات المفتوحة:**
- وقف الخسارة (وجني الربح إن وُجد) يُسجَّل **على المنصة نفسها** لحظة فتح الصفقة:
  - Binance: أمر STOP_MARKET لتقليص المركز، يُفعَّل بسعر العلامة (mark price).
  - Bybit: وقف خسارة على المركز.
  - OKX: أمر وقف مرفق بالصفقة.
- هذه الأوامر تُنفَّذ على خوادم المنصة **حتى لو كان البوت أو النفق أو البيت كله بلا إنترنت**.
- ما لا يمكن فعله أثناء السقوط: فتح صفقة جديدة، أو تحريك الوقف (الوقف المتحرك)، أو الإغلاق المبكر بإشارة.
- لهذا يجب أن يُحسب حجم كل صفقة على أساس أن البوت قد يكون "أعمى" لساعات.
- لا نستعمل خاصية "الإلغاء التلقائي عند الانقطاع" عند المنصات إذا كانت ستلغي أوامر وقف الخسارة أيضًا. يجب فحص ذلك قبل تفعيل أي منها.

## 6) صيانة وملاحظات
- **مرة كل شهر:**
  - افتح لوحة أوراكل وتأكد أن الفاتورة 0$.
  - شغّل `sudo wg show` على السيرفر.
  - أعد تشغيل السيرفر إذا طلب تحديث.
- **أمن السيرفر:**
  - الدخول بالمفتاح فقط، وهذا الوضع الافتراضي في Ubuntu عند أوراكل.
  - لا توجد على السيرفر أي مفاتيح منصات.
  - كل ما يمرّ عبره مشفّر بـ TLS من الحاوية إلى المنصة، فلا يستطيع السيرفر ولا أوراكل قراءته.
- **العنوان المحجوز يبقى ثابتًا حتى لو حذفت السيرفر.** إذا تعطل السيرفر، أنشئ واحدًا جديدًا واربط به العنوان نفسه (الخطوة B6)، ثم أعد C1 وC2 وC3. السيرفر الجديد يولّد مفتاحًا جديدًا، فحدّث `public-key` في الراوتر. لا حاجة لتعديل المنصات.
- **تغيّر عنوان البيت بعد انقطاع الكهرباء لا يؤثر:** الراوتر هو من يتصل بالسيرفر، ويجدد الاتصال كل 25 ثانية.
- **فرص لاحقة:** منطقة AWS في السعودية (متوقعة في ديسمبر 2026) وAzure في شرق السعودية (الربع الرابع 2026). تستحق المراجعة عند افتتاحها، كخيار احتياطي ثانٍ.
- **ما لم نتحقق منه:**
  - سعر العنوان المحجوز عند أوراكل.
  - هل الترقية إلى Pay As You Go تمنع الإيقاف صراحةً؟ المصدر رسالة من أوراكل في 2023 نقلها طرف ثالث.
  - أسعار Alibaba وHuawei في الرياض.
  - قائمة Binance الرسمية للدول الممنوعة، لأن الصفحة تعمل بالجافاسكربت ولم نستطع قراءتها.
  - **ابحث عن هذه النقاط بنفسك قبل الاعتماد عليها.**

---

## Appendix: evidence and sources (English)

**Oracle Cloud**
- Always Free resources (shapes, E2.1.Micro 50 Mbps cap, A1 2 OCPU/12 GB, home-region-only, 10 TB/month outbound, idle rule "95th percentile CPU < 20%, network < 20%, memory < 20% (A1) over 7 days"): https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm
- Free Tier overview (card + mobile phone at sign-up, home region chosen at sign-up, account stays active after the trial, upgrade to paid any time): https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier.htm
- Public IPs (ephemeral stays assigned on stop, deleted on terminate; reserved survives, movable within the region, 50 per region): https://docs.oracle.com/en-us/iaas/Content/Network/Tasks/managingpublicIPs.htm
- PAYG upgrade prevents idle stop (Oracle e-mail of Jan 2023 quoted by a third party, not re-confirmed in current docs): https://blog.51sec.org/2023/02/oracle-cloud-cleaning-up-idle-compute.html
- Saudi regions Jeddah (2020) and Riyadh (2024, Center3): https://www.oracle.com/sa/cloud/cloud-regions/riyadh/ and https://docs.oracle.com/iaas/releasenotes/changes/45cb2bf5-290f-40fb-af89-b7b9455f35fe/index.htm
- Ubuntu images on OCI ship iptables REJECT rules; insert rules above them; open the port in the security list too: https://blogs.oracle.com/developers/post/enabling-network-traffic-to-ubuntu-images-in-oracle-cloud-infrastructure
- Oracle Dubai building hit by interception debris (April 2026), services reported normal: https://www.datacenterdynamics.com/en/news/iran-attack-hits-an-oracle-data-center-in-dubai-causes-limited-damage/
- Oracle pricing page returned HTTP 403 to the fetcher; the reserved-IP price is therefore unverified.

**Other clouds**
- Google Dammam access: KSA billing address must buy through CNTXT for any region; Dammam needs invoiced billing: https://docs.cloud.google.com/docs/dammam-region-access ; individual onboarding reported unavailable: https://discuss.google.dev/t/ksa-region-cntxt-individual-onboarding-unavailable-completely-blocks-sandbox-testing/378547 ; e2-micro me-central2 ~$9.78/month (third-party list): https://gcloud-compute.com/me-central2.html
- AWS UAE/Bahrain damaged by drone strikes (March to April 2026), still offline mid-September 2026: https://www.developingtelecoms.com/telecom-technology/data-centres-networks/20842-awss-war-damaged-data-centres-in-bahrain-and-uae-still-offline.html ; https://www.theregister.com/2026/03/02/amazon_outages_middle_east/
- AWS Saudi region targeted for December 2026: https://www.channelinsider.com/infrastructure/news-aws-cloud-region-launch-emea-saudi-arabia/
- Azure Saudi Arabia East region from Q4 2026: https://news.microsoft.com/source/emea/2026/02/microsoft-confirms-saudi-arabia-datacenter-region-available-for-customers-to-run-cloud-workloads-from-q4-2026/
- Alibaba Cloud ECS region list shows "SAU (Riyadh - Partner Region)", me-central-1, zones a and b: https://www.alibabacloud.com/help/en/ecs/regions-and-zones
- Zenlayer Riyadh page: "virtual machines aren't available in Riyadh yet": https://cloud.zenlayer.com/datacenters/riyadh
- Saudi VPS listing (Wafai Cloud, July 2025, third-party directory): https://www.whtop.com/plans/wafaicloud.com/130703
- Saudi data-centre provider list: https://getdeploying.com/datacenters-in-saudi-arabia

**Exchanges and IP country**
- Bybit excluded jurisdictions (official help centre, updated 7 May 2026; read through a search excerpt because the page timed out when fetched directly): US, Chinese Mainland, Hong Kong, Singapore, Canada, North Korea, Cuba, Iran, Uzbekistan, Russian-controlled Ukrainian regions, Sevastopol, Sudan, Syria, **Dubai**: https://www.bybit.com/en/help-center/article/Service-Restricted-Countries
- Bybit Japan exit, IP blocking from 2026: https://cointelegraph.com/news/bybit-discontinue-services-japanese-residents-citing-regulations ; https://finance.yahoo.com/news/crypto-exchange-bybit-restrict-access-170424220.html
- OKX Risk & Compliance Disclosure (last updated 8 July 2026), Restricted Locations: Afghanistan, Canada, Cuba, Hong Kong, Iran, India, **Japan**, Malaysia, Nepal, North Korea, Syria, Crimea/Donetsk/Luhansk, certain US jurisdictions and territories, Uzbekistan; product limits in Australia, Bahamas, Brazil, Eritrea, Russia, South Korea, UK. Saudi Arabia, UAE, Bahrain and Singapore are not restricted: https://www.okx.com/en-us/help/risk-compliance-disclosure ; ToS (UAE residents via OKX Middle East, Singapore entities): https://www.okx.com/help/360021813691
- Binance moved Japanese residents to Binance Japan (2023, spot only): https://www.business-standard.com/amp/world-news/crypto-exchange-binance-launches-new-compliant-platform-for-users-in-japan-123052900248_1.html ; official "List of Prohibited Countries" page (JS-rendered, not readable by the fetcher): https://www.binance.com/en/legal/list-of-prohibited-countries ; Binance Bahrain terms cover Bahrain and GCC: https://www.binance.com/en/compliance/bahrain-terms-and-conditions

**MikroTik RouterOS 7.24**
- Policy routing: `lookup` falls back to main, `lookup-only-in-table` does not; `/routing/table/add name=... fib`: https://manual.mikrotik.com/docs/7.24/user-guides/routing-and-networking-protocols/policy-routing/
- `/routing/rule` properties and actions (lookup, lookup-only-in-table, unreachable, drop, mangle): https://manual.mikrotik.com/docs/7.24/cli-reference/routing/rule/
- WireGuard interface and peer properties (allowed-address, persistent-keepalive, responder, client-*): https://help.mikrotik.com/docs/spaces/ROS/pages/69664792/WireGuard

**Measurements (this session, from the laptop over Wi-Fi through the home router, TCP connect time to Oracle Object Storage endpoints, first cold connection excluded):** Jeddah 31-33 ms, Riyadh 28-32 ms, Dubai 136-160 ms, Singapore 197-207 ms, Tokyo 253-281 ms. Earlier sessions measured home to Binance fapi at about 288 ms. The relay's own path to Binance can only be measured after the server exists.
