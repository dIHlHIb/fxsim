% S3 saturating accumulator, written acc = acc + u(k) (no (:) assignment), ProductMode default
x = sin((0:3999)'*0.05)*0.9;
T = numerictype(1,16,14);
F = fimath('RoundingMethod','Nearest','OverflowAction','Saturate','SumMode','KeepLSB','SumWordLength',16);
u = fi(x,T,F);
acc = fi(0,T,F);
for k = 1:numel(u)
    acc = acc + u(k);
end
disp(double(acc)); disp(bin(acc));
