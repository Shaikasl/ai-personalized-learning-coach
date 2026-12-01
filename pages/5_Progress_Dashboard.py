import dashboard
import utils

utils.setup_page("Progress Dashboard", "📊")
plan = utils.require_plan()
utils.page_header("Progress Dashboard", f"{plan['title']} · {plan['subject']}")
dashboard.render(plan)
