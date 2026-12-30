function record(part,parts)
% record            builds the designs of models.json.gz in your Simulink, runs them and writes the values that came out to simulink_1_of_1.jsonl
% record(2,4)       only the second of four parts (start four MATLABs); a run that was stopped goes on where it ended
% Needs MATLAB, Simulink, Fixed-Point Designer, DSP System Toolbox, DSP HDL Toolbox, HDL Coder.
if nargin<2, part=1; parts=1; end
% It does not start while a model or library is open or a variable fxsim_rec_DS exists. WHILE IT RUNS, leave this MATLAB alone: it closes, unsaved, whatever model is open in it.
open_=find_system('SearchDepth',0,'Type','block_diagram');
if ~isempty(open_), error('record:open','Save and close your open Simulink models first (or start a new MATLAB): %s',strjoin(open_',', ')); end
if evalin('base','exist(''fxsim_rec_DS'',''var'')'), error('record:var','Your workspace holds a variable fxsim_rec_DS; rename it first.'); end
gone=onCleanup(@() evalin('base','clear fxsim_rec_DS'));
here=fileparts(mfilename('fullpath')); out=fullfile(here,sprintf('simulink_%d_of_%d.jsonl',part,parts)); done=0; if isfile(out), done=numel(strfind(fileread(out),newline)); end
work=tempname; mkdir(work); gunzip(fullfile(here,'models.json.gz'),work); D=jsondecode(fileread(fullfile(work,'models.json'))); if ~iscell(D), D=num2cell(D); end
D=D(floor((part-1)*numel(D)/parts)+1:floor(part*numel(D)/parts)); old=cd(work); back=onCleanup(@() cd(old)); addpath(here);
i=done+1; GS=12;
while i<=numel(D)
 k=i; while k<numel(D) && k-i+1<GS && strcmp(D{k+1}.step,D{i}.step) && strcmp(D{k+1}.stop,D{i}.stop), k=k+1; end
 R=group(D(i:k)); h=fopen(out,'a'); for j=1:numel(R), fprintf(h,'%s\n',jsonencode(R{j})); end, fclose(h); i=k+1;
 if mod(floor(k/100),1)==0 && floor(k/100)>floor((k-numel(R))/100), fprintf('%d of %d\n',k,numel(D)); end
end
fprintf('RECORDED %d of %d\n',numel(D),numel(D));
end
function R=group(E)
% disjoint designs in one model; a group that stops is halved until the one that stops stands alone
n=numel(E);
try, O=many(E); R=cell(1,n); for j=1:n, R{j}=struct('name',E{j}.name,'err','','outs',{O{j}}); end
catch e
 bdclose('all');
 if n>1, h=floor(n/2); R=[group(E(1:h)) group(E(h+1:n))]; return; end
 m=[e.identifier ' ' e.message]; for c=1:numel(e.cause), m=[m ' || ' e.cause{c}.identifier ' ' e.cause{c}.message]; end
 R={struct('name',E{1}.name,'err',m(1:min(end,900)),'outs',[])};
end
bdclose('all');
end
function O=many(E)
d=struct('step',E{1}.step,'stop',E{1}.stop,'blocks',{{}},'lines',{{}},'inputs',{{}}); no=zeros(1,numel(E));
c=@(v) tern(v);
for j=1:numel(E), x=E{j}; p=sprintf('d%d_',j); if numel(E)==1, p=''; end
 B=c(x.blocks); for q=1:numel(B), B{q}.n=[p B{q}.n]; if ~isfield(B{q},'p'), B{q}.p={}; end, B{q}=struct('n',B{q}.n,'lib',B{q}.lib,'p',{B{q}.p}); end
 L=c(x.lines); for q=1:numel(L), if isempty(L{q}.sys), L{q}.a=[p L{q}.a]; L{q}.b=[p L{q}.b]; else, L{q}.sys=[p L{q}.sys]; end, end
 I=c(x.inputs); for q=1:numel(I), I{q}.n=[p I{q}.n]; end
 d.blocks=[d.blocks reshape(B,1,[])]; d.lines=[d.lines reshape(L,1,[])]; d.inputs=[d.inputs reshape(I,1,[])]; if iscell(x.outs), no(j)=numel(x.outs); else, no(j)=size(x.outs,1); end
end
o=one(d); O=cell(1,numel(E)); a=0; for j=1:numel(E), O{j}=o(a+(1:no(j))); a=a+no(j); end
if a~=numel(o), error('nv:outs','outputs %d of %d',numel(o),a); end
end
function v=tern(v), if isempty(v), v={}; elseif ~iscell(v), v=num2cell(v); end, end
function o=one(d)
m='fxsim_rec_model'; if bdIsLoaded(m), close_system(m,0); end
new_system(m); c=getActiveConfigSet(m);
set_param(m,'SolverType','Fixed-step','Solver','FixedStepDiscrete','FixedStep',d.step,'StopTime',d.stop,'EnableMultiTasking','off','ProdHWDeviceType','Intel->x86-64 (Windows64)', ...
 'SaveFormat','Dataset','SaveOutput','on','OutputSaveName','yout','SaveTime','off','ReturnWorkspaceOutputs','on','ParameterOverflowMsg','error','ParameterDowncastMsg','error','LoadExternalInput','on','ExternalInput','fxsim_rec_DS','SignalLogging','off');
B=d.blocks; if ~iscell(B), B=num2cell(B); end
for i=1:numel(B), b=B{i}; p=b.p; if isempty(p), p={}; end
 if ~isempty(p), p=reshape(p,1,[]); end
 lib=sprintf('%s',strrep(b.lib,'\n',newline)); load1(lib);
 h=add_block(lib,[m '/' b.n]);
 if strcmp(b.lib,'built-in/Subsystem')||~isempty(regexp(b.lib,'Subsystem$','once')), end
 if contains(lib,'HDL Counter'), set_param(h,'CountMax','1'); end   % (the library maximum 25 stops a short word before the asked maximum is set)
 if ~isempty(p), set_param(h,p{:}); end
end
L=d.lines; if ~iscell(L), L=num2cell(L,2); end
for i=1:numel(L), l=L{i}; if isempty(l.sys), s=m; else, s=[m '/' l.sys]; end, add_line(s,l.a,l.b); end
ds=Simulink.SimulationData.Dataset; I=d.inputs; if isempty(I), I={}; elseif ~iscell(I), I=num2cell(I); end
for i=1:numel(I), x=I{i}; w=x.w; H=x.hex; if ~iscell(H), H=cellstr(H); end; K=numel(H)/w; H=char(H);
 switch x.k
  case 'double', v=hex2num(H);
  case 'single', v=typecast(uint32(hex2dec(H)),'single');
  case 'boolean', v=logical(hex2dec(H));
  otherwise, v=fi(zeros(size(H,1),1),x.s,x.wl,x.fl); v.hex=H;
 end
 v=reshape(v,[K w]); ts=timeseries(v,(0:K-1)'*x.st); ds=ds.addElement(ts,x.n); end
assignin('base','fxsim_rec_DS',ds); if isempty(I), set_param(m,'LoadExternalInput','off'); end
w=warning('off','all'); feval(m,[],[],[],'compile'); P=find_system(m,'SearchDepth',1,'BlockType','Outport'); ST=cell(1,numel(P)); for i=1:numel(P), z=get_param(P{i},'CompiledSampleTime'); if iscell(z), z=cell2mat(z(:)); end, ST{str2double(get_param(P{i},'Port'))}={mat2str(z,17),regexprep(get_param(P{i},'Name'),'^d\d+_','')}; end; feval(m,[],[],[],'term'); S=sim(m); y=S.yout; o={};
for i=1:y.numElements, e=y.getElement(i); v=e.Values; if isstruct(v), error('bus'); end
 t=v.Time; x=v.Data; n=numel(t);
 if size(x,1)~=n || ndims(x)>2, if n==1, x=reshape(x,1,[]); else, x=reshape(permute(x,[ndims(x) 1:ndims(x)-1]),n,[]); end, end
 q=struct('w',size(x,2),'t',t(:)','ty','','hex','','cst',ST{i}{1},'port',ST{i}{2}); k=class(x);
 switch k
  case 'double', q.ty=k; q.hex=reshape(cellstr(num2hex(x(:))),1,[]);
  case 'single', q.ty=k; q.hex=reshape(cellstr(num2hex(x(:))),1,[]);
  case 'logical', q.ty='boolean'; q.hex=reshape(cellstr(dec2hex(double(x(:)))),1,[]);
  otherwise, z=fi(x); z=z(:); f=numerictype(z);
   if strcmp(f.Scaling,'BinaryPoint'), q.ty=sprintf('fixdt(%d,%d,%d)',f.SignednessBool,f.WordLength,f.FractionLength); else, q.ty=f.tostring; end
   q.hex=reshape(cellstr(z.hex),1,[]);
 end
 o{end+1}=q; %#ok<AGROW>
end
end
function load1(lib), s=strtok(lib,'/'); if ~strcmp(s,'built-in') && ~bdIsLoaded(s), load_system(s); end, end
