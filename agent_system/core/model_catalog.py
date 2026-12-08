import os
import requests
from agent_system.core.settings_manager import AVAILABLE_MODELS
from agent_system.core.connectors.errors import failure


def _catalog(provider):
    endpoints = {
        "groq": "https://api.groq.com/openai/v1/models",
        "openrouter": "https://openrouter.ai/api/v1/models",
        "nvidia": "https://integrate.api.nvidia.com/v1/models",
    }
    url = endpoints[provider]
    key = os.getenv(f"{provider.upper()}_API_KEY")
    if not key and provider != "openrouter":
        raise ValueError(f"أضف مفتاح {provider} إلى إعدادات الخادم")
    try:
        response=requests.get(url,headers={'Authorization':'Bearer '+key} if key else {},timeout=15)
        if response.status_code!=200:raise ValueError(failure(provider,'catalog',response.status_code))
        return sorted({r['id'] for r in response.json()['data'] if r.get('id') and r.get('active',True)})
    except requests.RequestException:raise ValueError('تعذر جلب قائمة النماذج من المزود')


RETIRED_GROQ={'llama-3.3-70b-versatile':'openai/gpt-oss-120b','llama-3.1-8b-instant':'openai/gpt-oss-20b','qwen/qwen3-32b':'openai/gpt-oss-120b','gemma2-9b-it':'openai/gpt-oss-20b'}

def replacements(settings):
    result=[]
    for name,config in [('director',settings['director'])]+list(settings.get('workers',{}).items()):
        if config.get('provider')=='groq' and config.get('model') in RETIRED_GROQ:
            result.append({'role':name,'old':config['model'],'new':RETIRED_GROQ[config['model']]})
    return result


def catalog(provider):
    from agent_system.core.catalog_cache import cached_catalog
    return cached_catalog(provider, os.getenv(f"{provider.upper()}_API_KEY"), lambda: _catalog(provider))
