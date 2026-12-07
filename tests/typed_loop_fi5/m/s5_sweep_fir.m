% S5 word-length sweep over 5-tap FIR, error vs double reference
x = sin((0:399)'*0.05)*0.9;
b = [0.1 0.2 0.4 0.2 0.1];
ref = filter(b,1,x);
for wl = [8 10 12 14 16 18 20 24]
    F = fimath('RoundingMethod','Floor','OverflowAction','Saturate','SumMode','SpecifyPrecision','SumWordLength',wl+6,'SumFractionLength',wl-2+4,'ProductMode','SpecifyPrecision','ProductWordLength',wl+6,'ProductFractionLength',wl-2+4);
    u = fi(x,1,wl,wl-2,F);
    bq = fi(b,1,wl,wl-1,F);
    err = 0;
    for n = 5:numel(u)
        acc = fi(0,1,wl+6,wl+2,F);
        for j = 1:5
            acc(:) = acc + u(n-j+1)*bq(j);
        end
        err = max(err, abs(double(acc)-ref(n)));
    end
    fprintf('%d %.6f\n', wl, err);
end
