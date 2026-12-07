function record_flat_timing(folder)
% Record the native clocks only after the packaged flat checker succeeds.
addpath(folder); c=onCleanup(@()rmpath(folder)); timing=struct;
for names={'delay_demo','params'}
    m=names{1}; checker=['check_' m]; clear(checker); assert(strcmp(which(checker),fullfile(folder,[checker '.m']))); feval(checker); io=jsondecode(fileread(fullfile(folder,[m '_io.json'])));
    load_system(fullfile(folder,[m '.slx'])); cl=onCleanup(@()close_system(m,0));
    ds=Simulink.SimulationData.Dataset;
    for k=1:numel(io.inputs)
        x=io.inputs(k); if iscell(x), x=x{1}; end
        data=fi(zeros(numel(x.t),1),x.s,x.wl,x.fl); data.bin=char(cellstr(string(x.bins(:))));
        ds=ds.addElement(timeseries(data,double(x.t(:))),x.port);
    end
    in=Simulink.SimulationInput(m); in=in.setExternalInput(ds);
    in=in.setModelParameter('SaveTime','on','SaveOutput','on','SaveFormat','Dataset','ReturnWorkspaceOutputs','on');
    o=sim(in); r=struct; r.slx_sha256=io.model_sha256; r.manifest_sha256=filehash(fullfile(folder,[m '_manifest.json'])); r.tout=o.tout(:)'; r.ports=cell(1,o.yout.numElements);
    for j=1:o.yout.numElements
        v=o.yout.getElement(j); full=v.BlockPath.getBlock(1);
        r.ports{j}=struct('name',get_param(full,'Name'),'time',v.Values.Time(:)');
    end
    timing.(m)=r; clear cl
end
fid=fopen(fullfile(folder,'native-timing.json'),'w'); fprintf(fid,'%s\n',jsonencode(timing)); fclose(fid);
end
function h=filehash(p)
f=fopen(p,'rb'); assert(f>=0); done=onCleanup(@()fclose(f));
md=java.security.MessageDigest.getInstance('SHA-256'); md.update(fread(f,inf,'*uint8'));
h=lower(reshape(dec2hex(typecast(md.digest(),'uint8'),2).',1,[]));
end
