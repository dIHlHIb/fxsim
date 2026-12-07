for k = 1:64
    y = g(abs(7));
end
fprintf('%d', y);

function y = g(nargin)
    y = int8(nargin);
end
