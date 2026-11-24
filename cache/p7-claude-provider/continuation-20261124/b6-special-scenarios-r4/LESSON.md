# درس حدود المنتج والوقت

قراءة العقود الفعلية وجدت أن legacySTATUS يُرفض عمدًا؛ AccountStatusClient v1 القديم يطمس denial الرسمي exit1 إلىCLI_ERROR، بينما f6f أضافv2 محفوظًا. أصلح المساعد إسقاط denial فقط في طريقتيv1/v2، وبقيت بقية AST مطابقة. لا فتح legacy ولا ادعاء Core/account trust.

FAILED العام بعد READY ليس دليلexecve وحده: الـbridge يملكه exceptBaseException عام. المقترح يستعمل X خاصًا فقط داخل exceptOSError حولexecve، بعد guards وCLOEXEC؛ بقية الفشل لا يتحول إلى SPAWN_FAILED. wait الحقيقي ليس بالضرورة127 عند تسابق cleanup، لذلك لم يُخترع exitثابت.

إلغاءtask مباشر لا يثبت cancelled byCore؛ استُعمل original CallCancel wire/InvocationSession وSO_PEERCRED read الأصلي بلا self-probe مكرر. Root helper receipt منفصل عن local cancellation result الخالي منexit/signal، وانتظارhandlersالأصلية يحسم slot cleanup دون افتراض scheduling.

S20 لا يُختبر بخفضcap أوsignalمصطنعة: allocation1537MiB فوق1536MiB مع actual cgroup/headroom preflight تحت4GiB وTERM5 الحقيقي. S21 cap-closing قد يولدEPIPE؛ الـfakeيبقىحيًا تحت cancel/kill الأصلي بدل افتراضwaitstatus. كل ذلك SOURCE مقترح، لا قياسRSS أو runtime علىWindows. الفحوص الساكنة وتطبيق bytes لا تعطي phase acceptance. لا حذف/حاويات/SSHأوsyncمكرر؛ proof/build dirs تبقىمملوكةومحفوظة.
