const ids=['req','date_from','date_to','requester','plant','original_supplier','visteon_part_number','manufacturer_part_number','mpn_alternate','alternative_supplier'];
const labels={req:'REQ#',date_from:'Date from',date_to:'Date to',requester:'Requester',plant:'Plant',original_supplier:'Original Supplier',visteon_part_number:'Visteon Part Number',manufacturer_part_number:'Manufacturer Part Number',mpn_alternate:'MPN Alternate',alternative_supplier:'Alternative Supplier'};
let state={total:0,columns:[],sortBy:'Date of Request',sortDir:'desc',searched:false,optionsRequest:0};
let optionsTimer=null;
const el=id=>document.getElementById(id); const filters=()=>Object.fromEntries(ids.map(id=>[id,el(id).value.trim()]).filter(([,v])=>v));
async function post(url,body){const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!r.ok)throw new Error((await r.json()).detail||'Request failed');return r}
function toast(msg){el('toast').textContent=msg;el('toast').classList.remove('hidden');setTimeout(()=>el('toast').classList.add('hidden'),3500)}
function chips(){el('chips').innerHTML=Object.entries(filters()).map(([k,v])=>`<span class="chip"><b>${labels[k]}:</b> ${escapeHtml(v)}</span>`).join('')}
function escapeHtml(v){return String(v??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
async function loadOptions(){
  const requestNo=++state.optionsRequest;
  const snapshot=filters();
  try{
    const data=await (await post('/api/options',{filters:snapshot})).json();
    if(requestNo!==state.optionsRequest)return;
    for(const id of ['requester','plant','original_supplier','alternative_supplier']){
      const select=el(id), current=select.value;
      const values=data[id]||[];
      select.innerHTML=`<option value="">All ${labels[id].toLowerCase()}s</option>`+values.map(v=>`<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`).join('');
      if(values.includes(current)) select.value=current;
      else if(current){ select.value=''; }
    }
    chips();
  }catch(e){if(requestNo===state.optionsRequest)toast(e.message)}
}
function scheduleOptions(){
  clearTimeout(optionsTimer);
  optionsTimer=setTimeout(loadOptions,300);
}
function displayValue(column,value){
  if(value===null||value===undefined)return '';
  if((column==='Date of Request'||column==='Quote date')&&/^\d{4}-\d{2}-\d{2}(T.*)?$/.test(String(value))){
    const [y,m,d]=String(value).slice(0,10).split('-').map(Number);
    return `${m}/${d}/${y}`;
  }
  return value;
}
async function search(){el('status').textContent='Loading...';try{let data=await (await post('/api/search',{filters:filters(),page:1,page_size:200,sort_by:state.sortBy,sort_dir:state.sortDir,all_rows:true})).json();Object.assign(state,{total:data.total,columns:data.columns,searched:true});render(data.rows);chips();el('summary').textContent=`${data.total.toLocaleString()} result${data.total===1?'':'s'} found`;el('export').disabled=data.total===0;el('status').textContent=''}catch(e){el('status').textContent='';toast(e.message)}}
function render(rows){if(!rows.length){el('table-wrap').innerHTML='<div class="empty">No results match the selected filters.</div>';return}let h='<table><thead><tr>'+state.columns.map(c=>`<th data-col="${escapeHtml(c)}">${escapeHtml(c)}${state.sortBy===c?(state.sortDir==='asc'?' ▲':' ▼'):''}</th>`).join('')+'</tr></thead><tbody>';h+=rows.map(r=>'<tr>'+state.columns.map(c=>{const v=displayValue(c,r[c]);return `<td title="${escapeHtml(v)}">${escapeHtml(v)}</td>`}).join('')+'</tr>').join('')+'</tbody></table>';el('table-wrap').innerHTML=h;document.querySelectorAll('th').forEach(x=>x.onclick=()=>{state.sortDir=state.sortBy===x.dataset.col&&state.sortDir==='asc'?'desc':'asc';state.sortBy=x.dataset.col;search()})}
function showExport(){const f=filters();el('modal-text').textContent=`An Excel file will be generated with ${state.total.toLocaleString()} filtered result(s).`;el('modal-filters').innerHTML=Object.keys(f).length?'<ul>'+Object.entries(f).map(([k,v])=>`<li><b>${labels[k]}:</b> ${escapeHtml(v)}</li>`).join('')+'</ul>':'<p><b>No filters applied.</b> All results will be exported.</p>';el('modal').classList.remove('hidden')}
async function exportFile(){el('confirm').disabled=true;el('confirm').textContent='Generating...';try{const r=await post('/api/export',{filters:filters()});const blob=await r.blob();const a=document.createElement('a');a.href=URL.createObjectURL(blob);const d=r.headers.get('content-disposition')||'';a.download=(d.match(/filename="([^"]+)"/)||[])[1]||'export.xlsx';a.click();URL.revokeObjectURL(a.href);el('modal').classList.add('hidden');toast('Excel file generated successfully.')}catch(e){toast(e.message)}finally{el('confirm').disabled=false;el('confirm').textContent='Generate Excel'}}
el('search').onclick=()=>search();el('clear').onclick=()=>{ids.forEach(id=>el(id).value='');loadOptions();search()};el('export').onclick=showExport;el('cancel').onclick=()=>el('modal').classList.add('hidden');el('confirm').onclick=exportFile;el('refresh').onclick=async()=>{try{await post('/api/refresh',{});await loadOptions();await search();toast('Source data refreshed.')}catch(e){toast(e.message)}};['requester','plant','original_supplier','alternative_supplier','date_from','date_to'].forEach(id=>el(id).addEventListener('change',scheduleOptions));['req','visteon_part_number','manufacturer_part_number','mpn_alternate'].forEach(id=>el(id).addEventListener('input',scheduleOptions));loadOptions();
