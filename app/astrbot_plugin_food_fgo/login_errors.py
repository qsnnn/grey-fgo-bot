"""Safe user-facing login categories based on explicit protocol evidence."""
import re


def login_failure(state):
    error=str(state.get('error') or '')
    diagnostic=state.get('sdk_diagnostic') or {}
    official=str(diagnostic.get('message') or '')
    official_code=str(diagnostic.get('code') or '')
    if error=='PASSWORD_LOGIN_FAILED' and official=='PWD_INVALID':
        kind,title='credentials','账号或密码错误'
        explanation='官方未接受本次提交的游戏登录密码。请核对游戏账号和密码后，点击「重新授权所选账号」更新。'
    elif error=='RESPONSE_LIMIT':
        kind,title='data','数据读取失败'
        explanation='官方响应超过程序接收上限，请联系管理员调整读取程序；这不表示账号密码或验证码错误，无需反复重新绑定。'
    elif error in {'REMOTE_TIMEOUT','REMOTE_REQUEST_FAILED','REMOTE_TLS_VERIFY_FAILED'} or re.fullmatch(r'REMOTE_HTTP_5[0-9]{2}',error):
        kind,title='network','网络连接错误'
        explanation='连接官方服务失败、请求超时或服务暂不可用，请稍后重试。'
        if error=='REMOTE_TLS_VERIFY_FAILED':explanation='与官方服务建立安全连接失败，请稍后重试；持续失败时联系管理员。'
    elif error=='PASSWORD_VERIFICATION_REQUIRED' or error.startswith(('CAPTCHA_','GEETEST_')) or (error=='PASSWORD_LOGIN_FAILED' and official_code in {'200000','200001','200005','200006','200007','86154'}):
        kind,title='verification','验证码问题'
        explanation='官方验证尚未完成，请在验证窗口完成图片或滑块；若已过期，请重新发起验证。'
    else:
        kind,title='other','其他登录错误'
        explanation='登录未能完成，暂时无法归入账号密码、验证码或网络问题，请联系管理员核对官方返回。'
    lines=['错误类型：'+title,'说明：'+explanation]
    if official=='PWD_INVALID':lines.append('官方说明：PWD_INVALID（密码无效）')
    if re.fullmatch(r'-?[0-9]{1,12}',official_code):lines.append('官方错误码：'+official_code)
    if re.fullmatch(r'[A-Z0-9_]{1,100}',error):lines.append('诊断代码：'+error)
    return {'error_type':kind,'error_title':title,'message':'\n'.join(lines)}
