المقترح جاهز للمراجعة فقط؛ لم يُنفّذ عرض البريد أو منتج هوية للحسابات.

المصدر يملك ProviderId وAccountId وAuthStatus وProviderStatusReport، دون بريد. parserClaude الحالي يتجاهل البريد عمداً. خطةB11:1147 تعرضactiveaccountlabel، وP17FN8:1101 تربط الصفحة(provider,account). المطلوب إضافةحقلعرض منفصل، لااستعمالlabel كهوية.

العقد الأدنى: email_state=KNOWN|ABSENT|UNKNOWN معemail فقطعندKNOWN، ومصدررسمي ووقتتحقق وربطprovider/account/context/generation. ABSENT يحتاجقيمةغياب موثقة؛ missing/unsupported/timeout تظلUNKNOWN. حالةالدخول مستقلةعنالبريد وعنإمكانيةاستدعاءالنموذج. النتائجالمتأخرةبعدتغييرالحساب تُرفض، والبريدالقديملايلتصقبحسابآخر.

توثيقOpenAI: [CodexAppServer](https://learn.chatgpt.com/docs/app-server) يتيحaccount/read معrefreshToken:false، ويعرضemail لحسابChatGPT؛nullيعنيعدموجودبريد. لمأشغّله. يلزممطابقةمخططالنسخةالمثبتة، والتوثيقيصفapp-serverبأنهexperimentalوغيرمدعوملإنتاج؛هذهطريقةموثقةللهويةوليستقبولتشغيلياً.

Claude:ROOTأكدstatusرسميtrueوemail_presenttrue، دونحفظالعنوانهنا. [المرجعالرسمي](https://code.claude.com/docs/en/cli-reference) يوثقauthstatusJSON. CodexدخلChatGPTحسبROOT،وKimiأكملmanaged:kimi-code،ولكنالأخيراسممزودلابريد. بريدKimi/Grok/CopilotيظلUNKNOWNحتىيتوفرmetadataرسميآمن. تحديثROOT:واجهةAGYالرسميةأكدتالحسابوالبريدومستوىGoogleAIPlusبدونprompt،وأُغلقتجلسةROOTexit0؛لاعنوانمحفوظهناولاطريقةrefreshآليةمكتملة. الحالةالحاليةأربعةمؤكدةClaude/Codex/Kimi/AGY،وGrok/Copilotغيرمؤكدين. سجلالاتصالأمسمنفصلعنحالةاليوم،ولايوجدcanaryمدفوعةجديدة.

المستهلك:عرضخاصبالبورتالالموثقالمحمي،textContent/bidi-isolation/no-store،لاpromptsأوسجلاتأوالتقاطاتأوSSEعامأودفترالعقول. لاcredentialfiles/JWTdecodeولااستنتاجمنusernames/homelabels. الحساباتالمخططةai-*أخرىعنملاحظةtraderالحالية؛يلزمالربطبالسياقالصحيح.

refreshيرجعآخرملاحظةبوقتها،وبطلبmetadataصريحأوإشعارتغييررسمي؛مهمةواحدةللحسابوبدونretryأوcanaryأوbrain.testأوتغييرحساب. B6producerيعيداستعمالمالكspawnالمخطط؛B7يستهلكprojectionتحكممنفصلاً،ثمB11يعرضالبريدفيصفحةالعقل. هذهالأجزاءليستمكتملةحالياًوالبورتالplaceholder.

أولclaimمقترحملفانجديدانفقط:src/trader_domain/brain_identity.py وtests/unit/brain/test_account_identity.py لعقدL0ومحللاتmetadataوفروقnull/missing/malformed/context/race/privacy. لاI/Oولاربطنموذج. بعدهاROOTيclaimملفاتB6/B7/B11والtransportخصوصاً؛لاتعديللـPR13المجمدولاwirev1بصمت. التفاصيلوالhashesفيready.json وsource-proof.json.
