document.getElementById('login').onsubmit=async e=>{
  e.preventDefault();const form=e.currentTarget,button=form.querySelector('button'),note=document.getElementById('feedback');
  button.disabled=true;note.textContent='';
  try{const r=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(form)))});
    const data=await r.json();if(!r.ok)throw Error(data.detail||'Sign-in failed.');location.replace('/admin/');
  }catch(err){note.textContent=err.message;button.disabled=false;}
};
