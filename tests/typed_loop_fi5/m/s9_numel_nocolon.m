% S9 FIR, inner range uses numel(b), acc = acc + ... without (:), constructor with variables
x = sin((0:3999)'*0.05)*0.9;
T = numerictype(1,16,14); TA = numerictype(1,32,29);
F = fimath('RoundingMethod','Floor','OverflowAction','Wrap','SumMode','SpecifyPrecision','SumWordLength',32,'SumFractionLength',29,'ProductMode','SpecifyPrecision','ProductWordLength',32,'ProductFractionLength',29);
b = fi((1:15)/120,1,16,15,F);
u = fi(x,T,F);
y = zeros(numel(u),1);
ntap = numel(b);
for n = ntap:numel(u)
    acc = fi(0,TA,F);
    for j = 1:numel(b)
        acc = acc + u(n-j+1)*b(j);
    end
    y(n) = double(acc);
end
disp(sum(y));
