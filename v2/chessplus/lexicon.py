"""Russian and Simplified Chinese copy for the built-in reporting workspaces.

Keys are the original English strings. The two translations share one entry to
keep the catalogs in step. Values have their own namespace so a project called
"Orders" doesn't turn into a translated metric. Never use display text in SQL,
logical plans, templates or replay fingerprints.
"""

import re

_LANG = {"ru": 0, "zh": 1}

_VALUES = {
    "Design": ("Дизайн", "设计"),
    "Engineering": ("Разработка", "工程"),
    "Operations": ("Операции", "运营"),
    "Research": ("Исследования", "研究"),
    "North": ("Север", "北部"),
    "West": ("Запад", "西部"),
    "East": ("Восток", "东部"),
    "South": ("Юг", "南部"),
    "Online": ("Онлайн", "线上"),
    "Store": ("Магазин", "门店"),
    "Wholesale": ("Опт", "批发"),
    "Access": ("Доступ", "访问权限"),
    "Billing": ("Оплата", "付款"),
    "Chat": ("Чат", "在线聊天"),
    "Email": ("Электронная почта", "电子邮件"),
    "Total": ("Итого", "合计"),
}

_CATALOG = {
    "Project time and approvals · synthetic timesheets": (
        "Учёт и утверждение рабочего времени · учебные данные",
        "项目工时与审批 · 模拟工时表",
    ),
    "Field operations · synthetic shift log": (
        "Выездные работы · учебный журнал смен",
        "现场作业 · 模拟排班记录",
    ),
    "Orders and refunds · synthetic storefront": (
        "Заказы и возвраты · учебные данные магазина",
        "订单与退款 · 模拟商店数据",
    ),
    "Harbor support": ("Поддержка Harbor", "Harbor 客服"),
    "Synthetic support tickets grouped by opening date": (
        "Учебные заявки в поддержку по дате создания",
        "按创建日期统计的模拟客服工单",
    ),
    "Project": ("Проект", "项目"),
    "Team": ("Команда", "团队"),
    "Region": ("Регион", "地区"),
    "Channel": ("Канал", "渠道"),
    "Queue": ("Очередь", "队列"),
    "Site": ("Площадка", "站点"),
    "Logged hours": ("Учтённые часы", "已登记工时"),
    "All time entered, including pending entries.": (
        "Все внесённые часы, в том числе ожидающие утверждения.",
        "所有已登记的工时，包括待审批的工时。",
    ),
    "Approved hours": ("Утверждённые часы", "已批准工时"),
    "Time approved by a lead, including non-billable work.": (
        "Часы, утверждённые руководителем, включая те, за которые клиенту не выставляют счёт.",
        "负责人已批准的工时，包括不向客户计费的工时。",
    ),
    "Billable hours": ("Оплачиваемые часы", "计费工时"),
    "Approved time marked as chargeable to a client.": (
        "Утверждённые часы, отмеченные для выставления счёта клиенту.",
        "已获批准且标记为可向客户计费的工时。",
    ),
    "Net sales": ("Чистые продажи", "净销售额"),
    "Order amount less refunds, attributed to the original order date. Excludes tax.": (
        "Сумма заказов за вычетом возвратов, без налогов. Возвраты относятся к дате заказа.",
        "订单金额扣除退款后按原下单日期统计，不含税。",
    ),
    "Orders": ("Заказы", "订单数"),
    "Number of orders placed, including orders later refunded.": (
        "Число оформленных заказов, в том числе тех, по которым позже вернули деньги.",
        "已提交的订单总数，包括后来退款的订单。",
    ),
    "Refunds": ("Возвраты", "退款金额"),
    "Money refunded, attributed to the original order date.": (
        "Сумма возвратов по дате исходного заказа.",
        "按原下单日期统计的退款金额。",
    ),
    "Tickets": ("Заявки", "工单数"),
    "All tickets opened in the period, including unresolved tickets.": (
        "Все заявки, созданные за период, в том числе ещё не решённые.",
        "这段时间内创建的全部工单，包括尚未解决的工单。",
    ),
    "Resolution hours": ("Время решения", "解决时长"),
    "Total time to resolution for resolved tickets opened in the period.": (
        "Суммарное время до решения заявок, созданных за период. Учитываются только решённые заявки.",
        "这段时间内创建且已解决的工单从创建到解决所用的总时长。",
    ),
    "Breaches": ("Нарушения сроков", "超时工单数"),
    "Tickets opened in the period flagged as having missed the service deadline.": (
        "Заявки, созданные за период и отмеченные как просроченные.",
        "这段时间内创建且标记为超过服务时限的工单数。",
    ),
    "hours": ("ч", "小时"),
    "orders": ("шт.", "单"),
    "tickets": ("шт.", "张"),
    "All records": ("Все записи", "全部记录"),
    "All dates": ("За всё время", "全部日期"),
    "Total": _VALUES["Total"],
    "Monthly reference": ("Контрольные данные за месяц", "月度参考数据"),
    "The unit, totals and every group match the profile’s reference figures.": (
        "Единица измерения, итоги и значения по всем группам совпадают с контрольными данными профиля.",
        "单位、总计和各组数值均与配置中的参考数据一致。",
    ),
    "The unit, totals or groups differ from the profile’s reference figures. Review the source and mapping.": (
        "Единица измерения, итоги или группы отличаются от контрольных данных. Проверьте источник и привязку полей.",
        "单位、总计或分组与配置中的参考数据不一致。请核对数据源和字段映射。",
    ),
    "Metric": ("Показатель", "指标"),
    "Grouping": ("Группировка", "分组"),
    "Period": ("Период", "时间范围"),
    "Compare": ("Сравнение", "对比"),
    "Limit": ("Лимит", "数量上限"),
    "On": ("Вкл.", "开启"),
    "Off": ("Выкл.", "关闭"),
    "All": ("Все", "全部"),
}

_QUESTIONS = {
    "Show approved hours by project last month": (
        "Покажи утверждённые часы по проектам за прошлый месяц",
        "按项目显示上个月已批准的工时",
    ),
    "Top 3 projects by billable hours last quarter": (
        "Топ 3 проекта по оплачиваемым часам за прошлый квартал",
        "上季度计费工时最多的前3个项目",
    ),
    "Logged hours by team this month": (
        "Учтённые часы по командам за этот месяц",
        "本月各团队的已登记工时",
    ),
    "Approved hours for Design by project in May 2026": (
        "Утверждённые часы по проектам для отдела дизайна за май 2026",
        "2026年5月设计团队按项目统计的已批准工时",
    ),
    "Approved hours for Operations by project in May 2026": (
        "Утверждённые часы по проектам для операционного отдела за май 2026",
        "2026年5月运营团队按项目统计的已批准工时",
    ),
    "Net sales by region last month": (
        "Чистые продажи по регионам за прошлый месяц",
        "上个月各地区的净销售额",
    ),
    "Orders by channel this quarter": ("Заказы по каналам за этот квартал", "本季度各渠道的订单数"),
    "Refunds by region last quarter": (
        "Возвраты по регионам за прошлый квартал",
        "上季度各地区的退款金额",
    ),
    "Net sales for West by channel last month": (
        "Чистые продажи по каналам для региона Запад за прошлый месяц",
        "上个月西部地区各渠道的净销售额",
    ),
    "Tickets by queue last month": ("Заявки по очередям за прошлый месяц", "上个月各队列的工单数"),
    "Resolution hours by channel this month": (
        "Время решения по каналам за этот месяц",
        "本月各渠道的解决时长",
    ),
    "Breaches by queue last month": (
        "Нарушения сроков по очередям за прошлый месяц",
        "上个月各队列的超时工单数",
    ),
    "Tickets for Billing by channel this month": (
        "Заявки по каналам для очереди Оплата за этот месяц",
        "本月付款队列各渠道的工单数",
    ),
    "Compare with the previous period": ("Сравни с предыдущим периодом", "与上一期比较"),
    "Clear filters": ("Сбрось фильтры", "清除筛选条件"),
    "Only for Design": ("Только для отдела дизайна", "只看设计团队"),
    "Only for Beacon": ("Только для проекта Beacon", "只看Beacon"),
    "Only for East": ("Только для региона Восток", "只看东部"),
    "Only for Online": ("Только для канала Онлайн", "只看线上"),
    "Only for Access": ("Только для очереди Доступ", "只看访问权限"),
    "Only for Chat": ("Только для канала Чат", "只看在线聊天"),
    "Break that down by project": ("Разбей по проектам", "按项目细分"),
    "Break that down by team": ("Разбей по командам", "按团队细分"),
    "Break that down by region": ("Разбей по регионам", "按地区细分"),
    "Break that down by channel": ("Разбей по каналам", "按渠道细分"),
    "Break that down by queue": ("Разбей по очередям", "按队列细分"),
    "Break that down by site": ("Разбей по площадкам", "按站点细分"),
    "What about logged hours?": ("А как насчёт учтённых часов?", "已登记工时呢？"),
    "What about approved hours?": ("А как насчёт утверждённых часов?", "已批准工时呢？"),
    "What about billable hours?": ("А как насчёт оплачиваемых часов?", "计费工时呢？"),
    "What about net sales?": ("А как насчёт чистых продаж?", "净销售额呢？"),
    "What about orders?": ("А как насчёт заказов?", "订单数呢？"),
    "What about refunds?": ("А как насчёт возвратов?", "退款金额呢？"),
    "What about tickets?": ("А как насчёт заявок?", "工单数呢？"),
    "What about resolution hours?": ("А как насчёт времени решения?", "解决时长呢？"),
    "What about breaches?": ("А как насчёт нарушений сроков?", "超时工单数呢？"),
}

_PERIOD_REQUIRED = (
    "Для сравнения выберите неделю, месяц, квартал или год.",
    "请选择要对比的周、月、季度或年份。",
)
_GROUP_REQUIRED = ("Выберите один доступный признак группировки.", "每次请选择一个可用的分组字段。")
_PROMPT = {
    "That name has several meanings. Specify its dimension or full label.": (
        "Такое название встречается несколько раз. Уточните поле или укажите полное название.",
        "该名称有多种含义。请指定字段或输入完整名称。",
    ),
    "Choose an available filter value from the workspace.": (
        "Выберите одно из значений фильтра в этом рабочем пространстве.",
        "请从当前工作区选择可用的筛选值。",
    ),
    "Ask a question of 1 to 500 characters.": (
        "Введите вопрос длиной от 1 до 500 символов.",
        "请输入 1 至 500 个字符的问题。",
    ),
    "Use one comparison with the previous period.": (
        "Укажите одно сравнение с предыдущим периодом.",
        "每次只能与上一期对比一次。",
    ),
    "Use one comparison instruction.": (
        "Оставьте одно условие сравнения.",
        "请只指定一种对比方式。",
    ),
    "Specify a single top count between 1 and 50.": (
        "Укажите одно число от 1 до 50 для размера рейтинга.",
        "请指定一个 1 至 50 之间的排名数量。",
    ),
    "Group by one dimension at a time.": _GROUP_REQUIRED,
    "Group by one available dimension at a time.": _GROUP_REQUIRED,
    "Specify which metric to rank.": ("Укажите показатель для ранжирования.", "请指定排名指标。"),
    "Choose one reporting period or compare it with the previous period.": (
        "Выберите один период или сравните его с предыдущим.",
        "请选择一个统计周期，或将其与上一期对比。",
    ),
    "Name the filter to remove, or ask to clear filters.": (
        "Укажите, какой фильтр убрать, или попросите сбросить все фильтры.",
        "请指定要移除的筛选条件，或清除全部筛选条件。",
    ),
    "Choose a single reporting period.": ("Выберите один отчётный период.", "请选择一个统计周期。"),
    "Use one filter value per dimension.": (
        "Выберите одно значение для каждого поля.",
        "每个字段只能选一个筛选值。",
    ),
    "Which metric did you mean?": ("Какой показатель вы имели в виду?", "您指的是哪个指标？"),
    "I couldn't match the full question. Use one metric and known filters.": (
        "Не удалось разобрать весь вопрос. Укажите один показатель и фильтры из каталога.",
        "无法完整理解问题。请指定一个指标，并使用目录中的筛选条件。",
    ),
    "Use a single instruction for each filter, grouping or limit.": (
        "Укажите каждое условие фильтрации, группировки или ограничения только один раз.",
        "同一筛选、分组或数量限制只能指定一次。",
    ),
    "Name a metric or a change to the current report.": (
        "Укажите показатель или уточните, что изменить в отчёте.",
        "请指定指标，或说明要如何修改当前报表。",
    ),
    "Name a metric to start a report.": (
        "Сначала выберите показатель для отчёта.",
        "请先选择报表指标。",
    ),
    "Specify the dimension to rank.": (
        "Укажите, какие группы ранжировать.",
        "请指定要排名的分组字段。",
    ),
    "Choose a week, month, quarter or year to compare.": _PERIOD_REQUIRED,
    "Choose a week, month, quarter or year before comparing.": _PERIOD_REQUIRED,
    "Compare with the preceding period of the same length.": (
        "Сравните с предыдущим периодом той же длительности.",
        "请与上一相同长度的周期对比。",
    ),
    "Use 'compare with the previous period' for a historical report.": (
        "Для прошлых отчётов используйте «Сравни с предыдущим периодом».",
        "查看历史报表时，请使用“与上一期比较”。",
    ),
    "Specify a calendar year, YYYY-MM, or a supported relative period.": (
        "Укажите год, месяц в формате ГГГГ-ММ или период, например «прошлый месяц».",
        "请指定年份、年和月（YYYY-MM）或支持的相对时间范围，例如“上个月”。",
    ),
    "Invalid receipt plan.": ("Некорректный план в файле отчёта.", "结果凭据中的查询计划无效。"),
    "Invalid receipt filters.": (
        "Некорректные фильтры в файле отчёта.",
        "结果凭据中的筛选条件无效。",
    ),
    "Choose an available metric.": ("Выберите доступный показатель.", "请选择可用的指标。"),
    "Choose an available grouping.": ("Выберите доступную группировку.", "请选择可用的分组字段。"),
    "Invalid reporting period.": ("Некорректный отчётный период.", "统计周期无效。"),
    "Rank between 1 and 50 groups and specify a dimension.": (
        "Выберите поле группировки и укажите число групп от 1 до 50.",
        "请选择一个分组字段并指定前 1 至 50 名。",
    ),
    "Use a single value for each filter.": (
        "Укажите одно значение для каждого фильтра.",
        "每个筛选条件只能指定一个值。",
    ),
    "That filter is unavailable in the current workspace.": (
        "Этот фильтр недоступен в текущем рабочем пространстве.",
        "当前工作区不支持这个筛选条件。",
    ),
    "Choose the workspace that issued this version 1 receipt.": (
        "Выберите рабочее пространство, где был сохранён этот отчёт версии 1.",
        "请选择生成此版本 1 结果凭据的工作区。",
    ),
    "Select a CHESS+ report template.": (
        "Выберите шаблон отчёта CHESS+.",
        "请选择 CHESS+ 报表模板。",
    ),
    "The metric definition, dimensions or scope differ. Review the target catalog.": (
        "Определение показателя, поля или набор данных не совпадают. Проверьте каталог.",
        "指标定义、分组字段或数据范围不同。请检查目标工作区的目录。",
    ),
    "Please specify one metric and the filters or period to use.": (
        "Укажите один показатель и нужные фильтры или период.",
        "请指定一个指标以及筛选条件或时间范围。",
    ),
    "Local planning failed. Check Ollama and the installed model.": (
        "Не удалось составить план. Проверьте Ollama и установленную модель.",
        "本地查询规划失败。请检查 Ollama 和已安装的模型。",
    ),
    "The local model returned an invalid plan. Try a simpler question.": (
        "Локальная модель вернула некорректный план. Попробуйте упростить вопрос.",
        "本地模型返回了无效的查询计划，请尝试简化问题。",
    ),
    "This result is unavailable in this workspace. Start a new analysis.": (
        "Этот результат недоступен в данном рабочем пространстве. Начните новый анализ.",
        "当前工作区无法访问此结果。请开始新的分析。",
    ),
    "Unknown workspace.": ("Рабочее пространство не найдено.", "未找到工作区。"),
    "Query unavailable. Check the database and reporting profile.": (
        "Не удалось выполнить запрос. Проверьте базу данных и настройки отчёта.",
        "查询失败。请检查数据库和报表配置。",
    ),
    "No matching records for this selection.": (
        "По заданным условиям записей нет.",
        "没有符合当前条件的记录。",
    ),
}

_TEXT = _CATALOG | _QUESTIONS | _PROMPT


def value_label(value: str, lang: str) -> str:
    """Translate a known sample value, preserving proper names and unknown labels."""
    if lang in _LANG and value in _VALUES:
        return _VALUES[value][_LANG[lang]]
    return value


def translate(text: str, lang: str) -> str:
    """Translate known UI copy. Unrecognized operator-provided text passes through."""
    if lang not in _LANG:
        return text
    idx = _LANG[lang]
    if text in _TEXT:
        return _TEXT[text][idx]
    if text.startswith("Only for "):
        value = value_label(text.removeprefix("Only for "), lang)
        return (f"Только для {value}", f"只看{value}")[idx]
    if match := re.fullmatch(
        r"Choose a period on or before the reporting date \((\d{4}-\d{2}-\d{2})\)\.", text
    ):
        return (
            f"Выберите период, начинающийся не позднее даты отчёта ({match[1]}).",
            f"请选择开始日期不晚于报表日期（{match[1]}）的时间范围。",
        )[idx]
    return text
