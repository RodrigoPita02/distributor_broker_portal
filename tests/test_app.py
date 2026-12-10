from fastapi.testclient import TestClient
from app.main import app
client=TestClient(app)
def test_health():
    r=client.get('/api/health'); assert r.status_code==200; assert r.json()['sheet']=='Distributor_Broker to buy'; assert r.json()['rows']>0
def test_combined_search():
    r=client.post('/api/search',json={'filters':{'plant':'REYNOSA','original_supplier':'Murata','req':'Q072637'},'page':1,'page_size':50})
    assert r.status_code==200; body=r.json(); assert body['total']>0
    assert all(x['Plant']=='REYNOSA' and x['Original Supplier']=='Murata' and 'Q072637' in x['REQ#'] for x in body['rows'])
def test_export():
    r=client.post('/api/export',json={'filters':{'req':'Q072637'}}); assert r.status_code==200; assert len(r.content)>1000

def test_dropdown_options_react_to_text_filter():
    narrow=client.post('/api/options',json={'filters':{'req':'Q072637'}}).json()
    broad=client.post('/api/options',json={'filters':{'req':'Q'}}).json()
    assert set(narrow['plant']).issubset(set(broad['plant']))
    assert len(broad['plant']) >= len(narrow['plant'])

def test_dates_api_and_export_are_consistent():
    result=client.post('/api/search',json={'filters':{'req':'Q072637'},'page':1,'page_size':10}).json()
    assert result['rows'][0]['Date of Request'][:10].count('-') == 2
    from io import BytesIO
    from openpyxl import load_workbook
    response=client.post('/api/export',json={'filters':{'req':'Q072637'}})
    wb=load_workbook(BytesIO(response.content),data_only=True)
    ws=wb['Filtered Results']; header=[c.value for c in ws[1]]
    cell=ws.cell(2,header.index('Date of Request')+1)
    assert cell.number_format == 'm/d/yyyy'

def test_all_rows_returns_complete_filtered_dataset():
    body={'filters':{},'page':1,'page_size':25,'all_rows':True}
    result=client.post('/api/search',json=body).json()
    assert result['total'] == len(result['rows'])
    assert result['pages'] == 1
    assert result['total'] >= 4548
